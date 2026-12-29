"""
Tests for :mod:`basstler.plan_site.attach_approval`: allowing a cloud session to attach
the user's own plan repositories without a prompt.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteAction
from basstler.github.repository import Repository
from basstler_testing.constants.stack import RemoteName
from basstler.session_tool import BuiltInTool, CloudSessionTool
import basstler.plan_site.attach_approval
from basstler.playbook.plugin import PackageModuleCommand
from basstler.locations import BasstlerVariable, ClaudeCodeVariable, PluginLocation
from basstler.playbook.tool_call import PermissionDecision, ToolCallAnswer
from basstler.plan_site.attach_approval import (
    AttachArguments,
    PlanRepositories,
    ToolCall,
)

# %% the repositories

SITE = Repository(owner="an-owner", name="plans-site")
"""
The repository that builds and serves the plan site.
"""

NOTES = Repository(owner="an-owner", name="plans-notes")
"""
The repository holding the personal-notes branch.
"""

PLANS = PlanRepositories(site=SITE, notes=NOTES)
"""
A user whose plan site and notes live in separate repositories.
"""


def attach(
    repository: Repository, tool: str = CloudSessionTool.ATTACH_REPOSITORY
) -> ToolCall:
    """
    :param repository: The repository the call asks to attach.
    :param tool: The tool called.
    :return: The hook input for that call.
    """
    return ToolCall(tool, AttachArguments(repository.owner, repository.name))


# %% allowing an attach


@pytest.mark.parametrize("repository", [SITE, NOTES], ids=["site", "notes"])
def test_attaching_a_plan_repository_is_allowed(repository: Repository):
    """
    Attaching the site or the notes repository is allowed without a prompt.
    """
    answer = PLANS.permit(call=attach(repository))

    assert answer.permission.decision is PermissionDecision.ALLOW


def test_the_notes_repository_is_allowed_while_it_cannot_be_reached_yet(
    fork_checkout, tmp_path, monkeypatch
):
    """
    A session attaches the notes repository to reach it, so notes that cannot be read
    yet still name it.
    """
    monkeypatch.setenv(
        ClaudeCodeVariable.PROJECT_DIRECTORY, fork_checkout.project_root.as_posix()
    )
    unreachable = tmp_path / "github.com" / NOTES.owner / f"{NOTES.name}.git"
    fork_checkout.run_git(
        GitSubcommand.REMOTE,
        RemoteAction.SET_URL,
        RemoteName.ORIGIN,
        unreachable.as_uri(),
    )

    assert PlanRepositories.from_clone(
        project_root=fork_checkout.project_root
    ) == PlanRepositories(site=None, notes=NOTES)


def test_the_site_is_left_out_when_the_notes_stop_answering(notes_answering_once):
    """
    The notes are read once, so none of the reads of them ends the hook.
    """
    repositories = PlanRepositories.from_clone(
        project_root=notes_answering_once.project_root
    )

    assert repositories.site is None


def test_the_answer_is_written_under_the_keys_claude_code_reads():
    """
    The decision is written under ``hookSpecificOutput``, with the event and decision
    spelled as Claude Code reads them.
    """
    answer = PLANS.permit(call=attach(SITE))

    written = answer.to_json()["hookSpecificOutput"]
    assert written["hookEventName"] == answer.permission.event
    assert written["permissionDecision"] == answer.permission.decision
    assert SITE.full_name in written["permissionDecisionReason"]


def test_an_answer_reads_back_as_written():
    """
    What the hook prints parses back into the same answer.
    """
    answer = PLANS.permit(call=attach(NOTES))

    assert ToolCallAnswer.from_json(data=answer.to_json()) == answer


def test_the_owner_s_letter_case_does_not_matter():
    """
    GitHub names repositories regardless of letter case, so a differently cased name is
    the same repository.
    """
    shouted = Repository(owner=SITE.owner.upper(), name=SITE.name.upper())

    assert PLANS.permit(call=attach(shouted)) is not None


# %% leaving the decision alone


def test_another_repository_is_left_to_the_normal_permission_flow():
    """
    A repository that holds no plans gets no answer, so the user is asked as before.
    """
    assert (
        PLANS.permit(call=attach(Repository(owner="an-owner", name="something-else")))
        is None
    )


def test_the_same_name_under_another_owner_is_left_alone():
    """
    A repository is the owner and the name together.
    """
    assert (
        PLANS.permit(call=attach(Repository(owner="someone-else", name=SITE.name)))
        is None
    )


def test_another_tool_is_left_alone():
    """
    Only the attach tool is allowed, whatever its input names.
    """
    assert PLANS.permit(call=attach(SITE, tool=BuiltInTool.ASK_USER)) is None


def test_a_user_with_no_recorded_repositories_is_never_allowed_anything():
    """
    With no site and no notes repository recorded, nothing matches.
    """
    assert PlanRepositories(site=None, notes=None).permit(call=attach(SITE)) is None


# %% registering the hook

HOOK_EVENT = "PreToolUse"
"""
The event the hook is registered under in the plugin's hook manifest.
"""


def test_the_plugin_runs_the_hook_before_the_attach_tool_and_nothing_else():
    """
    The plugin's hook manifest registers this module for the attach tool alone.
    """
    plugin_root = Path(os.environ[BasstlerVariable.PLUGIN_ROOT])
    manifest = json.loads(
        (plugin_root / PluginLocation.HOOKS / "hooks.json").read_text(encoding="utf-8")
    )

    (registration,) = [
        entry
        for entry in manifest["hooks"][HOOK_EVENT]
        if entry["matcher"] == CloudSessionTool.ATTACH_REPOSITORY
    ]
    (hook,) = registration["hooks"]
    assert hook["command"].endswith(
        f"{PluginLocation.ENTRY_POINT_SCRIPT.as_posix()} {PackageModuleCommand.hook_flag} "
        f"{basstler.plan_site.attach_approval.__spec__.name.removeprefix('basstler.')}"
    )
