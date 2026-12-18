"""
Tests for :mod:`basstler.playbook.prompt`: the playbook's prompt steps, run when the
user submits a prompt, each writing down what was asked.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import basstler.playbook.prompt
from basstler.playbook.hook_event import HookEvent
from basstler.playbook.playbook import Playbook
from basstler.playbook.plugin import PackageModuleCommand, PluginFiles
from basstler.playbook.prompt import PromptRecord, SubmittedPrompt
from basstler.playbook.step_failure import HookWarning
from basstler.plugin_root import PluginRoot
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation, PlaybookSnippet
from basstler_testing.plugin_hooks import project_with_playbook, run_hook_module
from basstler_testing.prompt_steps import PromptAuthorRecord, PromptTextRecord

# %% the steps that run


@pytest.fixture
def prompt() -> SubmittedPrompt:
    """
    :return: A two-line answer quoting a branch.
    """
    text = TextFile(DatasetLocation.PROMPT_SUBMITTED).read()
    return SubmittedPrompt.from_json(json.loads(text))


def test_every_step_writes_down_the_prompt_and_a_failure_warns_the_user(
    tmp_path: Path, prompt: SubmittedPrompt
):
    """
    A step that raises leaves the others recording, and the user is warned what was not
    recorded.
    """
    playbook = Playbook((PromptAuthorRecord(), PromptTextRecord()))
    warning = PromptRecord(playbook).answer(tmp_path, prompt)
    assert (warning, TextFile(tmp_path / PromptTextRecord().record).read()) == (
        HookWarning(
            "not recorded: PromptAuthorRecord raised LookupError: "
            "no record of whom the prompt came from"
        ),
        prompt.prompt,
    )


def test_a_prompt_every_step_records_gives_no_warning(
    tmp_path: Path, prompt: SubmittedPrompt
):
    """
    With every step done, the hook says nothing.
    """
    assert (
        PromptRecord(Playbook((PromptTextRecord(),))).answer(tmp_path, prompt) is None
    )


# %% the hook registration


def test_the_plugin_records_each_prompt_once_a_playbook_has_prompt_steps(
    tmp_path: Path,
):
    """
    One registration, for every prompt, runs the prompt steps.
    """
    playbook = Playbook((PromptTextRecord(), PromptAuthorRecord()))
    registrations = PluginFiles.from_playbook(PluginRoot(tmp_path), playbook)
    (group,) = registrations.hook_registrations.hooks[HookEvent.USER_PROMPT_SUBMIT]
    assert [handler.command for handler in group.hooks] == [
        PackageModuleCommand(basstler.playbook.prompt).command_line
    ]


def test_a_playbook_without_prompt_steps_registers_no_recording(tmp_path: Path):
    """
    No step, no process started on every prompt.
    """
    registrations = PluginFiles.from_playbook(PluginRoot(tmp_path), Playbook(()))
    assert HookEvent.USER_PROMPT_SUBMIT not in registrations.hook_registrations.hooks


# %% run as Claude Code runs it


def test_the_recording_run_as_its_module_warns_of_the_failed_step_and_succeeds(
    tmp_path: Path, prompt: SubmittedPrompt
):
    """
    Run as Claude Code runs it, one step writes the prompt down and the other's failure
    is printed as the warning, never as a decision that would block the prompt.
    """
    project_root = project_with_playbook(tmp_path, PlaybookSnippet.PROMPT_STEPS)
    text = TextFile(DatasetLocation.PROMPT_SUBMITTED).read()
    printed = json.loads(
        run_hook_module(basstler.playbook.prompt, project_root, text).stdout
    )
    record = TextFile(project_root / PromptTextRecord().record).read()
    assert (printed, record) == (
        PromptRecord.answer_hook_input(project_root, text).to_json(),
        prompt.prompt,
    )


@pytest.mark.parametrize(
    ("snippet", "hook_input"),
    [
        (PlaybookSnippet.UNDECLARED, DatasetLocation.PROMPT_SUBMITTED),
        (PlaybookSnippet.PROMPT_STEPS, DatasetLocation.TURN_AWAITING_NO_SUBAGENT),
    ],
    ids=["unreadable playbook", "input of another event"],
)
def test_a_recording_that_cannot_read_its_steps_or_the_prompt_warns_and_succeeds(
    tmp_path: Path, snippet: PlaybookSnippet, hook_input: DatasetLocation
):
    """
    The recording breaking before any step runs still lets the prompt through: the hook
    exits successfully and prints only the warning.
    """
    project_root = project_with_playbook(tmp_path, snippet)
    text = TextFile(hook_input).read()
    printed = json.loads(
        run_hook_module(basstler.playbook.prompt, project_root, text).stdout
    )
    assert printed == PromptRecord.answer_hook_input(project_root, text).to_json()
