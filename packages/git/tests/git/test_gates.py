"""
Tests for :mod:`basstler.git.gates`: the git commands refused before they run, and the
ones that only look like them.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.git.gates import HookSkippingCommitGate, UnleasedForcePushGate
from basstler.playbook.tool_call import Refused, ToolCall, ToolCallGate
from basstler.session_tool import BuiltInTool


def is_refused(gate: ToolCallGate, command: str) -> bool:
    """
    :return: Whether *gate* refuses the shell command.
    """
    call = ToolCall(BuiltInTool.RUN_SHELL_COMMAND, {"command": command})
    return isinstance(gate.run(Path.cwd(), call), Refused)


# %% commits skipping the hooks


@pytest.mark.parametrize(
    "command",
    [
        "git commit --no-verify -m x",
        "git commit -m x --no-verify",
        "git commit -n",
        "git commit -anm x",
        "git commit --no-verif",
        "cd repo && git -C other -c user.name=x commit --no-verify",
        "git add . ; GIT_EDITOR=true git commit --amend --no-verify",
        "timeout 60 git commit --no-verify -m x",
        "bash -c 'git commit --no-verify'",
        "echo $(git commit --no-verify)",
    ],
)
def test_a_commit_skipping_the_hooks_is_refused(command: str):
    """
    Each spelling of a commit that runs no hook.
    """
    assert is_refused(HookSkippingCommitGate(), command)


@pytest.mark.parametrize(
    "command",
    [
        "git commit -m x",
        "git commit -m 'refuse --no-verify'",
        "git commit -m --no-verify",
        "git commit --message --no-verify",
        "git commit -mn",
        "git commit -am n",
        "git commit -uno -m x",
        "git commit -m x -- --no-verify",
        "git commit -F - <<'EOF'\ngit commit --no-verify\nEOF",
        'git commit -m "$(cat <<\'EOF\'\ngit commit --no-verify isn\'t "allowed"\nEOF\n)"',
        "git commit --no-verbose -m x",
        "grep -rn -- --no-verify .",
        "grep 'git commit --no-verify' log",
        "echo git commit --no-verify",
        "git log -n 3",
        "git log --grep=--no-verify",
        "git push -n",
        "# git commit --no-verify\nls",
    ],
)
def test_a_command_running_the_hooks_is_let_through(command: str):
    """
    Each command that commits with the hooks, or only mentions skipping them.
    """
    assert not is_refused(HookSkippingCommitGate(), command)


# %% pushes overwriting a branch unchecked


@pytest.mark.parametrize(
    "command",
    [
        "git push --force",
        "git push -f origin main",
        "git push -uf origin main",
        "git push origin +main",
        "git push origin main +HEAD:refs/heads/other",
        "git push origin -- +main",
        "git push --force --force-with-lease",
        "git push --force-with-lease origin +main",
        "cd repo && git -C other push origin x --force",
        "git fetch\ngit push --force",
        "timeout 60 git push --force",
    ],
)
def test_a_push_overwriting_unchecked_is_refused(command: str):
    """
    Each spelling of a forced push; a lease beside ``--force`` or a plus is not checked
    by git.
    """
    assert is_refused(UnleasedForcePushGate(), command)


@pytest.mark.parametrize(
    "command",
    [
        "git push",
        "git push -u origin branch",
        "git push --force-with-lease",
        "git push --force-with-lease=main:abc123 origin main",
        "git push --force-with-lease --force-if-includes origin main",
        "git push -o +ci.skip origin main",
        "git push -of origin main",
        "git push --push-option --force origin main",
        "git fetch origin +main:main",
        "git fetch --force",
        "git worktree remove --force x",
        "git commit -m 'git push --force'",
        "grep 'push --force' log",
        "rm -f push",
        "git push origin main && rm -f x",
    ],
)
def test_a_push_checked_by_git_is_let_through(command: str):
    """
    Each push git itself refuses when it would lose commits, and commands only
    mentioning force.
    """
    assert not is_refused(UnleasedForcePushGate(), command)


# %% what the refusals say


@pytest.mark.parametrize(
    ("gate", "command", "correction"),
    [
        (HookSkippingCommitGate(), "git commit -n", "without"),
        (UnleasedForcePushGate(), "git push -f", "--force-with-lease"),
    ],
)
def test_a_refusal_says_how_to_do_it_right(
    gate: ToolCallGate, command: str, correction: str
):
    """
    Each refusal names the way that is let through.
    """
    call = ToolCall(BuiltInTool.RUN_SHELL_COMMAND, {"command": command})
    assert correction in gate.run(Path.cwd(), call).correction
