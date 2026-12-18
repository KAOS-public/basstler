"""
Tests for :mod:`basstler.playbook.tool_result`: the playbook's record steps, run after a
tool call, each writing down what the call did.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import basstler.playbook.tool_result
from basstler.playbook.hook_event import HookEvent
from basstler.playbook.playbook import Playbook
from basstler.playbook.plugin import PackageModuleCommand, PluginFiles
from basstler.playbook.step_failure import HookWarning
from basstler.playbook.tool_result import ToolResult, ToolResultRecord
from basstler.plugin_root import PluginRoot
from basstler.regular_expression import RegularExpression
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation, PlaybookSnippet
from basstler_testing.plugin_hooks import project_with_playbook, run_hook_module
from basstler_testing.record_steps import CommandRecord
from basstler_testing.tool_call_steps import ShellArguments
from .tool_result_steps import (
    FailingShellRecord,
    LabelledFileChangeRecord,
    LabelledShellRecord,
)

# %% the steps that run


def recorded_result(hook_input: DatasetLocation) -> ToolResult:
    """
    :param hook_input: A dataset ``PostToolUse`` hook input.
    :return: The finished tool call it describes.
    """
    return ToolResult.from_json(json.loads(TextFile(hook_input).read()))


@pytest.fixture
def shell_result() -> ToolResult:
    """
    :return: A push the shell ran.
    """
    return recorded_result(DatasetLocation.TOOL_RESULT_COMMAND)


def test_the_steps_for_the_called_tool_run_in_order(
    tmp_path: Path, shell_result: ToolResult
):
    """
    Each step recording shell commands runs, in playbook order, and a step recording
    file changes does not.
    """
    runs: list[str] = []
    playbook = Playbook(
        (
            LabelledShellRecord("first", runs),
            LabelledFileChangeRecord("file change", runs),
            LabelledShellRecord("second", runs),
        )
    )
    warning = ToolResultRecord(playbook).record(tmp_path, shell_result)
    assert (warning, runs) == (None, ["first", "second"])


def test_a_failing_step_warns_the_user_and_the_later_steps_still_run(
    tmp_path: Path, shell_result: ToolResult
):
    """
    A step that raises does not keep the others from recording; the user is warned what
    was not recorded.
    """
    runs: list[str] = []
    playbook = Playbook(
        (FailingShellRecord("failing", runs), LabelledShellRecord("later", runs))
    )
    warning = ToolResultRecord(playbook).record(tmp_path, shell_result)
    assert (warning, runs) == (
        HookWarning(
            "not recorded: FailingShellRecord raised PermissionError: "
            "the record is read-only"
        ),
        ["failing", "later"],
    )


def test_a_step_is_given_the_call_s_input_and_response(
    tmp_path: Path, shell_result: ToolResult
):
    """
    A step reads what the tool was called with from the finished call.
    """
    ToolResultRecord(Playbook((CommandRecord(),))).record(tmp_path, shell_result)
    assert TextFile(tmp_path / CommandRecord().record).read() == (
        f"{ShellArguments.from_json(shell_result.tool_input).command}\n"
    )


def test_the_warning_is_written_under_the_key_claude_code_shows_the_user():
    """
    The warning is printed as the message Claude Code shows the user.
    """
    warning = HookWarning("not recorded: a step raised OSError: disk full")
    assert warning.to_json() == {"systemMessage": warning.message}


# %% the hook registration


def test_the_plugin_records_after_calls_of_the_tools_the_steps_name(tmp_path: Path):
    """
    One registration runs the record steps, after shell and file-change calls only.
    """
    playbook = Playbook(
        (LabelledShellRecord("shell"), LabelledFileChangeRecord("edit"))
    )
    registrations = PluginFiles.from_playbook(PluginRoot(tmp_path), playbook)
    (group,) = registrations.hook_registrations.hooks[HookEvent.POST_TOOL_USE]
    matcher = RegularExpression(group.matcher).compiled()
    assert [handler.command for handler in group.hooks] == [
        PackageModuleCommand(basstler.playbook.tool_result).command_line
    ]
    assert [
        bool(matcher.fullmatch(tool)) for tool in ("Bash", "Edit", "Write", "Read")
    ] == [True, True, True, False]


def test_a_playbook_without_record_steps_registers_no_recording(tmp_path: Path):
    """
    No step, no process started after every tool call.
    """
    registrations = PluginFiles.from_playbook(PluginRoot(tmp_path), Playbook(()))
    assert HookEvent.POST_TOOL_USE not in registrations.hook_registrations.hooks


# %% run as Claude Code runs it


def test_the_recording_run_as_its_module_writes_the_record_and_prints_nothing(
    tmp_path: Path, shell_result: ToolResult
):
    """
    Run as Claude Code runs it, the project playbook's step writes its record, and the
    hook says nothing.
    """
    project_root = project_with_playbook(tmp_path, PlaybookSnippet.RECORD_STEPS)
    hook_input = TextFile(DatasetLocation.TOOL_RESULT_COMMAND).read()
    printed = run_hook_module(
        basstler.playbook.tool_result, project_root, hook_input
    ).stdout
    record = TextFile(project_root / CommandRecord().record).read()
    assert (printed, record) == (
        "",
        f"{ShellArguments.from_json(shell_result.tool_input).command}\n",
    )


@pytest.mark.parametrize(
    ("snippet", "hook_input"),
    [
        (PlaybookSnippet.RECORD_STEPS, DatasetLocation.TOOL_RESULT_FILE_READ),
        (PlaybookSnippet.UNDECLARED, DatasetLocation.TOOL_RESULT_COMMAND),
        (PlaybookSnippet.RECORD_STEPS, DatasetLocation.TURN_AWAITING_NO_SUBAGENT),
    ],
    ids=["step raised", "unreadable playbook", "input of another event"],
)
def test_a_recording_that_fails_warns_the_user_and_succeeds(
    tmp_path: Path, snippet: PlaybookSnippet, hook_input: DatasetLocation
):
    """
    A step or the recording itself failing never blocks the session: the hook exits
    successfully and prints the warning naming what was not recorded.
    """
    project_root = project_with_playbook(tmp_path, snippet)
    text = TextFile(hook_input).read()
    printed = json.loads(
        run_hook_module(basstler.playbook.tool_result, project_root, text).stdout
    )
    assert printed == ToolResultRecord.record_hook_input(project_root, text).to_json()
