"""
Tests for the gates of :mod:`basstler.playbook.tool_call`, whose own error never holds a
call up, and for :mod:`basstler.playbook.gate_events`, which counts what they did.
"""

from __future__ import annotations

import json
from pathlib import Path
from uuid import UUID, uuid4

import pytest

import basstler.playbook.tool_call
from basstler.locations import SessionStateLocation
from basstler.playbook.gate_events import GateCount, GateEventLog, GateOutcome
from basstler.playbook.hooks_command import gate_counts
from basstler.playbook.playbook import Playbook, PlaybookFile
from basstler.playbook.session_state import SessionState
from basstler.playbook.step_failure import HookWarning, StepFailure, UndoneWork
from basstler.playbook.tool_call import (
    Allowed,
    Refused,
    ToolCall,
    ToolCallAnswer,
    ToolCallCheck,
)
from basstler.session_tool import BuiltInTool
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation, PlaybookSnippet
from basstler_testing.plugin_hooks import project_with_playbook, run_hook_module

from .tool_call_steps import (
    BrokenGate,
    FailingShellStep,
    RecordingShellStep,
    RefusingGate,
)

BREAKAGE = HookWarning.for_failures(
    UndoneWork.NOT_CHECKED, (StepFailure("BrokenGate", LookupError("no rule")),)
)
"""
What the user is told when :class:`BrokenGate` breaks.
"""


@pytest.fixture
def shell_call() -> ToolCall:
    """
    :return: A shell command of a session.
    """
    return ToolCall(BuiltInTool.RUN_SHELL_COMMAND, {"command": "ls"}, uuid4())


def check_of(tmp_path: Path, *steps: RecordingShellStep) -> ToolCallCheck:
    """
    :return: The check of a playbook of *steps*, its sessions' state in *tmp_path*.
    """
    return ToolCallCheck(Playbook(steps), tmp_path)


# %% a gate that breaks


def test_a_broken_gate_lets_the_call_through_and_warns(
    tmp_path: Path, shell_call: ToolCall
):
    """
    No decision is given, so the normal permission flow goes on, and the user is told.
    """
    check = check_of(tmp_path, BrokenGate("broken"))
    assert check.answer(tmp_path, shell_call) == BREAKAGE


@pytest.mark.parametrize(
    "decided",
    [Refused("Wrong.", "A rule.", "Do it right."), Allowed("it is harmless")],
    ids=["refusal", "allowance"],
)
def test_another_step_still_decides_when_a_gate_breaks(
    tmp_path: Path, shell_call: ToolCall, decided: Refused | Allowed
):
    """
    The decision stands, and the breakage is told with it.
    """
    check = check_of(
        tmp_path, BrokenGate("broken"), RecordingShellStep("later", answer=decided)
    )
    assert check.answer(tmp_path, shell_call) == ToolCallAnswer(
        decided.answer.permission, BREAKAGE.message
    )


def test_a_count_that_cannot_be_written_leaves_the_refusal_standing(
    tmp_path: Path, shell_call: ToolCall
):
    """
    A file where the sessions' directory should be breaks the count, not the gate.
    """
    not_a_directory = tmp_path / "file"
    TextFile(not_a_directory).write("")
    answer = check_of(not_a_directory, RefusingGate("refusing")).answer(
        tmp_path, shell_call
    )
    assert answer.permission == RefusingGate.refusal.answer.permission


# %% counting what the gates did


def test_each_gate_s_refusals_and_breakages_are_counted_over_all_sessions(
    tmp_path: Path,
):
    """
    Two sessions' refusals and one breakage add up, by gate.
    """
    call = ToolCall(BuiltInTool.RUN_SHELL_COMMAND, {"command": "ls"}, uuid4())
    other_call = ToolCall(BuiltInTool.RUN_SHELL_COMMAND, {"command": "ls"}, uuid4())
    check_of(tmp_path, BrokenGate("broken"), RefusingGate("refusing")).answer(
        tmp_path, call
    )
    check_of(tmp_path, RefusingGate("refusing")).answer(tmp_path, other_call)
    assert GateEventLog.counts_in(tmp_path) == (
        GateCount("BrokenGate", refusals=0, breakages=1),
        GateCount("RefusingGate", refusals=2, breakages=0),
    )


@pytest.mark.parametrize(
    "step",
    [RecordingShellStep("silent"), FailingShellStep("asking")],
    ids=["silent step", "step that asks"],
)
def test_a_step_that_is_no_gate_is_not_counted(
    tmp_path: Path, shell_call: ToolCall, step: RecordingShellStep
):
    """
    Only gates are counted.
    """
    check_of(tmp_path, step).answer(tmp_path, shell_call)
    assert GateEventLog.counts_in(tmp_path) == ()


def test_the_command_a_gate_refused_is_not_written_down(tmp_path: Path):
    """
    A command may hold a secret, so only what the gate did is kept.
    """
    session_id = uuid4()
    call = ToolCall(
        BuiltInTool.RUN_SHELL_COMMAND, {"command": "login hunter2"}, session_id
    )
    check_of(tmp_path, RefusingGate("refusing")).answer(tmp_path, call)
    path = SessionState(session_id, tmp_path).path_of(SessionStateLocation.GATE_EVENTS)
    (event,) = (json.loads(line) for line in TextFile(path).read().splitlines())
    assert "hunter2" not in TextFile(path).read()
    assert event["outcome"] == GateOutcome.REFUSED


def test_the_command_prints_a_line_for_each_gate(
    session: SessionState, capsys: pytest.CaptureFixture[str]
):
    """
    ``basstler hooks gate-counts`` names each gate with both counts.
    """
    call = ToolCall(
        BuiltInTool.RUN_SHELL_COMMAND, {"command": "ls"}, session.session_id
    )
    check_of(session.sessions_directory, RefusingGate("refusing")).answer(
        Path.cwd(), call
    )
    gate_counts()
    (count,) = GateEventLog.counts_in(session.sessions_directory)
    assert capsys.readouterr().out.splitlines() == [count.description]


# %% run as Claude Code runs it


def test_a_gate_run_as_the_hook_runs_it_counts_for_the_session(tmp_path: Path):
    """
    The hook reads the session from its input and counts the refusal in its state.
    """
    project_root = project_with_playbook(tmp_path, PlaybookSnippet.GATES)
    hook_input = TextFile(DatasetLocation.TOOL_CALL_REFUSED).read()
    run_hook_module(basstler.playbook.tool_call, project_root, hook_input)
    session_id = UUID(json.loads(hook_input)["session_id"])
    (gate,) = PlaybookFile(project_root).read().components
    sessions = project_root / ".cache" / SessionStateLocation.SESSIONS
    log = GateEventLog(SessionState(session_id, sessions))
    assert [(event.gate, event.outcome) for event in log.events()] == [
        (type(gate).__name__, GateOutcome.REFUSED)
    ]
