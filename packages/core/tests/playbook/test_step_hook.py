"""
Tests for :mod:`basstler.playbook.step_hook`: the hook command running a playbook's
steps of one kind on its event's input.
"""

from __future__ import annotations

from pathlib import Path

from basstler.playbook.step_hook import StepHook
from basstler.playbook.tool_call import ToolCall, ToolCallCheck

# %% the input a hook reads


def test_a_step_hook_reads_the_input_model_it_binds():
    """
    The tool-call check reads its event's input as a tool call.
    """
    assert ToolCallCheck.bound_type_argument(StepHook) is ToolCall


def test_input_that_is_no_json_is_answered_as_a_failure_to_read_it(tmp_path: Path):
    """
    What the hook prints for unreadable input is its own answer for a failure.
    """
    answer = ToolCallCheck.answer_hook_input(tmp_path, "not json")
    assert answer.permission.reason.startswith(
        "not checked: reading the hook input raised"
    )
