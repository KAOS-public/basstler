"""
Tests for :mod:`basstler.playbook.tool_result`: the playbook's record steps, run after a
tool call, each writing down what the call did.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.playbook.playbook import Playbook
from basstler.playbook.step_failure import HookWarning
from basstler.playbook.tool_result import ToolResult, ToolResultRecord
from basstler.session_tool import BuiltInTool

from .tool_result_steps import (
    FailingShellRecord,
    LabelledFileChangeRecord,
    LabelledShellRecord,
)

# %% the steps that run


@pytest.fixture
def shell_result() -> ToolResult:
    """
    :return: A push the shell ran.
    """
    return ToolResult(
        BuiltInTool.RUN_SHELL_COMMAND, {"command": "git push origin HEAD"}, {}
    )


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


def test_the_warning_is_written_under_the_key_claude_code_shows_the_user():
    """
    The warning is printed as the message Claude Code shows the user.
    """
    warning = HookWarning("not recorded: a step raised OSError: disk full")
    assert warning.to_json() == {"systemMessage": warning.message}
