"""
Tests for :mod:`basstler.playbook.tool_call`: the playbook's tool-call steps, run in
order for the called tool, whose first refusal refuses the call, and the answer a hook
prints for them.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from basstler.playbook.hook_event import HookEvent
from basstler.playbook.playbook import Playbook
from basstler.playbook.tool_call import (
    Allowed,
    PermissionDecision,
    Refused,
    ToolCall,
    ToolCallAnswer,
    ToolCallCheck,
)
from basstler.session_tool import BuiltInTool

from .tool_call_steps import (
    ExitingShellStep,
    FailingShellStep,
    MisansweringShellStep,
    RecordingFileChangeStep,
    RecordingShellStep,
)

# %% the answers steps give

REFUSAL = Refused(
    "The commit skips the repository's hooks.",
    "Every commit runs the pre-commit hooks.",
    'Commit again without "--no-verify".',
)
"""
What a step answers to refuse a call.
"""

ALLOWANCE = Allowed("it only reads the working tree")
"""
What a step answers to allow a call.
"""


@pytest.fixture
def shell_call() -> ToolCall:
    """
    :return: A shell command listing the packages.
    """
    return ToolCall(BuiltInTool.RUN_SHELL_COMMAND, {"command": "ls packages"})


def decision_of(answer: ToolCallAnswer | None) -> PermissionDecision | None:
    """
    :return: What *answer* decides, ``None`` for no answer.
    """
    return None if answer is None else answer.permission.decision


# %% the order the steps run in


def test_the_steps_run_in_order_up_to_the_first_refusal(
    tmp_path: Path, shell_call: ToolCall
):
    """
    The first refusal answers for the call, and no step after it runs.
    """
    runs: list[str] = []
    playbook = Playbook(
        (
            RecordingShellStep("allow", runs, ALLOWANCE),
            RecordingShellStep("refuse", runs, REFUSAL),
            RecordingShellStep("later", runs),
        )
    )
    answer = ToolCallCheck(playbook).answer(tmp_path, shell_call)
    assert (answer, runs) == (REFUSAL.answer, ["allow", "refuse"])


def test_with_no_refusal_the_first_allowance_answers(
    tmp_path: Path, shell_call: ToolCall
):
    """
    Of two allowances, the first one's reason is given.
    """
    playbook = Playbook(
        (
            RecordingShellStep("silent"),
            RecordingShellStep("allow", answer=ALLOWANCE),
            RecordingShellStep("also allow", answer=Allowed("it is harmless")),
        )
    )
    assert ToolCallCheck(playbook).answer(tmp_path, shell_call) == ALLOWANCE.answer


def test_a_call_no_step_answers_is_left_alone(tmp_path: Path, shell_call: ToolCall):
    """
    With no step answering, the normal permission flow decides.
    """
    playbook = Playbook((RecordingShellStep("silent"),))
    assert ToolCallCheck(playbook).answer(tmp_path, shell_call) is None


def test_only_the_steps_for_the_called_tool_run(tmp_path: Path, shell_call: ToolCall):
    """
    A step checking file changes neither runs nor answers for a shell command.
    """
    runs: list[str] = []
    playbook = Playbook(
        (
            RecordingFileChangeStep("file change", runs, REFUSAL),
            RecordingShellStep("shell", runs),
        )
    )
    answer = ToolCallCheck(playbook).answer(tmp_path, shell_call)
    assert (answer, runs) == (None, ["shell"])


# %% a step that cannot check


def test_a_failing_step_asks_the_user_saying_what_was_not_checked(
    tmp_path: Path, shell_call: ToolCall
):
    """
    A step that raises has the user asked, and the reason names the step and the error.
    """
    playbook = Playbook((FailingShellStep("failing"),))
    permission = ToolCallCheck(playbook).answer(tmp_path, shell_call).permission
    assert (permission.decision, permission.reason) == (
        PermissionDecision.ASK,
        "not checked: FailingShellStep raised LookupError: "
        "no record of the session's pull request",
    )


@pytest.mark.parametrize(
    ("later_answer", "decision"),
    [(ALLOWANCE, PermissionDecision.ASK), (REFUSAL, PermissionDecision.DENY)],
    ids=["allowance", "refusal"],
)
def test_a_failing_step_is_overruled_only_by_a_refusal(
    tmp_path: Path,
    shell_call: ToolCall,
    later_answer: Refused | Allowed,
    decision: PermissionDecision,
):
    """
    A later allowance never lets a call through that a step could not check; a later
    refusal still refuses it.
    """
    playbook = Playbook(
        (FailingShellStep("failing"), RecordingShellStep("later", answer=later_answer))
    )
    answer = ToolCallCheck(playbook).answer(tmp_path, shell_call)
    assert decision_of(answer) is decision


@pytest.mark.parametrize(
    "step",
    [MisansweringShellStep("misanswering"), ExitingShellStep("exiting")],
    ids=["answer deciding nothing", "process exit"],
)
def test_a_step_neither_answering_nor_raising_an_error_asks_the_user(
    tmp_path: Path, shell_call: ToolCall, step: RecordingShellStep
):
    """
    A step answering with something that is no allowance or refusal, or ending the
    process, is not obeyed.
    """
    playbook = Playbook((step,))
    answer = ToolCallCheck(playbook).answer(tmp_path, shell_call)
    assert decision_of(answer) is PermissionDecision.ASK


# %% what Claude Code is told


def test_a_refusal_says_what_is_wrong_the_rule_and_what_to_do_instead():
    """
    The reason reads as the save scripts' refusals do.
    """
    assert REFUSAL.reason == (
        "The commit skips the repository's hooks. "
        "This breaks the rule: Every commit runs the pre-commit hooks. "
        'Instead: Commit again without "--no-verify".'
    )


def test_the_answer_is_written_under_the_keys_claude_code_reads():
    """
    The decision is written under ``hookSpecificOutput``, with the event, decision and
    reason spelled as Claude Code reads them.
    """
    assert ALLOWANCE.answer.to_json() == {
        "hookSpecificOutput": {
            "hookEventName": HookEvent.PRE_TOOL_USE,
            "permissionDecision": PermissionDecision.ALLOW,
            "permissionDecisionReason": ALLOWANCE.justification,
        }
    }


def test_an_answer_reads_back_as_written():
    """
    What a hook prints parses back into the same answer.
    """
    assert ToolCallAnswer.from_json(ALLOWANCE.answer.to_json()) == ALLOWANCE.answer


def test_a_reason_cannot_change_the_shape_of_the_answer():
    """
    Quotes, braces and line breaks in a reason are written as text of the reason, so the
    printed answer holds exactly one decision.
    """
    reason = 'done"}, "permissionDecision": "deny"}\n{"continue": false'
    printed = json.dumps(Allowed(reason).answer.to_json())
    assert json.loads(printed) == {
        "hookSpecificOutput": {
            "hookEventName": HookEvent.PRE_TOOL_USE,
            "permissionDecision": PermissionDecision.ALLOW,
            "permissionDecisionReason": reason,
        }
    }


def test_a_reason_that_is_no_text_is_refused():
    """
    An answer is validated before it is printed, so a reason of another type never
    reaches Claude Code.
    """
    with pytest.raises(ValidationError):
        Allowed(["allow"]).answer
