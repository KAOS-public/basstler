"""
Tests for :mod:`basstler.playbook.turn_end`: the playbook's turn-end steps, run phase by
phase up to the first that keeps the turn going or holds the later steps.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest

import basstler.playbook.turn_end
from basstler.playbook.playbook import Playbook
from basstler.playbook.hook_event import HookEvent
from basstler.playbook.plugin import PackageModuleCommand
from basstler.playbook.turn_end import (
    ContinuedTurn,
    EndingTurn,
    LaterStepsHeld,
    TurnEnd,
    TurnEndDecision,
)

from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation, PlaybookSnippet
from basstler_testing.plugin_hooks import (
    ending_turn,
    project_with_playbook,
    registered_hook_commands,
    run_hook_module,
)
from .turn_end_steps import (
    AttemptCountingReviewStep,
    ChangingStep,
    PushedWorkStep,
    SilentlyFailingStep,
    UnreachableReviewStep,
)

# %% the order the steps run in

KEPT_GOING = ContinuedTurn("Review the work before it is marked viewed.")
"""
What a step answers to keep the turn going.
"""


@pytest.fixture
def turn() -> EndingTurn:
    """
    :return: A turn ending with nothing running in the background but a shell command.
    """
    return ending_turn(DatasetLocation.TURN_AWAITING_NO_SUBAGENT)


def test_the_steps_changing_the_work_run_before_those_acting_on_it(
    tmp_path: Path, turn: EndingTurn
):
    """
    A step acting on the pushed work runs after one changing it, though listed first.
    """
    runs: list[str] = []
    playbook = Playbook(
        (PushedWorkStep("mark viewed", runs), ChangingStep("review", runs))
    )
    TurnEnd(playbook).run(tmp_path, turn)
    assert runs == ["review", "mark viewed"]


def test_a_step_keeping_the_turn_going_leaves_the_later_steps_for_its_next_end(
    tmp_path: Path, turn: EndingTurn
):
    """
    The first step keeping the turn going answers for the turn, and no step after it
    runs.
    """
    runs: list[str] = []
    playbook = Playbook(
        (ChangingStep("review", runs, KEPT_GOING), PushedWorkStep("mark viewed", runs))
    )
    assert (TurnEnd(playbook).run(tmp_path, turn), runs) == (KEPT_GOING, ["review"])


def test_a_step_holding_the_later_steps_ends_the_turn_without_them(
    tmp_path: Path, turn: EndingTurn
):
    """
    A step waiting for unfinished work lets the turn end, and no step after it runs.
    """
    runs: list[str] = []
    playbook = Playbook(
        (
            ChangingStep("review", runs, LaterStepsHeld()),
            PushedWorkStep("mark viewed", runs),
        )
    )
    assert (TurnEnd(playbook).run(tmp_path, turn), runs) == (None, ["review"])


def test_a_turn_every_step_lets_end_ends(tmp_path: Path, turn: EndingTurn):
    """
    With no step keeping it going, the turn ends.
    """
    playbook = Playbook((ChangingStep("review"), PushedWorkStep("mark viewed")))
    assert TurnEnd(playbook).run(tmp_path, turn) is None


# %% a step whose failure keeps the turn going


@pytest.fixture
def turn_end_in(tmp_path: Path):
    """
    :return: A function building the turn's end of a playbook, keeping session state
        in this test's directory.
    """
    return lambda *steps: TurnEnd(Playbook(steps), tmp_path / "sessions")


def test_a_failure_that_keeps_the_turn_going_gives_the_error_as_the_reason(
    tmp_path: Path, turn: EndingTurn, turn_end_in
):
    """
    The step's error is Claude's next instruction, and no step after it runs.
    """
    runs: list[str] = []
    turn_end = turn_end_in(
        UnreachableReviewStep("review", runs), PushedWorkStep("mark viewed", runs)
    )
    assert (turn_end.run(tmp_path, turn), runs) == (
        ContinuedTurn(
            "A turn-end step could not run: UnreachableReviewStep raised "
            "ConnectionError: the pull request cannot be reached. Fix what it needs "
            "before the turn ends; the same error does not keep the turn going again."
        ),
        ["review"],
    )


def test_the_same_failure_lets_the_turn_end_the_second_time(
    tmp_path: Path, turn: EndingTurn, turn_end_in
):
    """
    Asked once, the same error ends the turn, still leaving the later steps for a later
    turn's end.
    """
    runs: list[str] = []
    turn_end = turn_end_in(
        UnreachableReviewStep("review", runs), PushedWorkStep("mark viewed", runs)
    )
    turn_end.run(tmp_path, turn)
    assert (turn_end.run(tmp_path, turn), runs) == (None, ["review", "review"])


def test_a_failure_whose_message_changes_keeps_the_turn_going_only_once(
    tmp_path: Path, turn: EndingTurn, turn_end_in
):
    """
    The same step failing with the same error type is the same failure, whatever its
    message says, so three turn ends keep the turn going once.
    """
    turn_end = turn_end_in(AttemptCountingReviewStep("review"))
    answers = [turn_end.run(tmp_path, turn) for _ in range(3)]
    assert [isinstance(answer, ContinuedTurn) for answer in answers] == [
        True,
        False,
        False,
    ]


def test_a_turn_a_stop_hook_kept_going_is_not_kept_going_by_a_failure(
    tmp_path: Path, turn: EndingTurn, turn_end_in
):
    """
    Once a stop hook kept the turn going, a failure lets it end and is not recorded as
    asked, so the next turn that ends on its own is asked about it.
    """
    turn_end = turn_end_in(UnreachableReviewStep("review"))
    continued = replace(turn, stop_hook_active=True)
    answers = (turn_end.run(tmp_path, continued), turn_end.run(tmp_path, turn))
    assert (answers[0], isinstance(answers[1], ContinuedTurn)) == (None, True)


def test_another_failure_keeps_the_turn_going_again(
    tmp_path: Path, turn: EndingTurn, turn_end_in
):
    """
    Only the reason already given is not given twice.
    """
    turn_end_in(UnreachableReviewStep("review")).run(tmp_path, turn)
    later = UnreachableReviewStep("review", error=TimeoutError("no answer"))
    answer = turn_end_in(later).run(tmp_path, turn)
    assert isinstance(answer, ContinuedTurn)


def test_another_session_is_asked_about_the_same_failure(
    tmp_path: Path, turn: EndingTurn, turn_end_in
):
    """
    What one session was asked is kept for that session alone.
    """
    turn_end = turn_end_in(UnreachableReviewStep("review"))
    first = turn_end.run(tmp_path, turn)
    other_session = replace(turn, session_id=uuid4())
    assert turn_end.run(tmp_path, other_session) == first


def test_a_step_not_declaring_it_still_ends_the_turn_on_failure(
    tmp_path: Path, turn: EndingTurn, turn_end_in
):
    """
    Without the declaration, a step's error ends the hook as before.
    """
    with pytest.raises(ConnectionError):
        turn_end_in(SilentlyFailingStep("review")).run(tmp_path, turn)


# %% what Claude Code sends and is told


@pytest.mark.parametrize(
    ("hook_input", "awaits_subagent"),
    [
        (DatasetLocation.TURN_AWAITING_SUBAGENT, True),
        (DatasetLocation.TURN_AWAITING_NO_SUBAGENT, False),
    ],
)
def test_a_turn_awaits_a_subagent_only_while_one_runs_in_the_background(
    hook_input: DatasetLocation, awaits_subagent: bool
):
    """
    A code review running as a background agent is awaited; a shell command is not.
    """
    assert ending_turn(hook_input).awaits_subagent is awaits_subagent


def test_the_turn_is_kept_going_with_the_reason_given():
    """
    The answer blocks the turn's end, with the step's reason as Claude's instruction.
    """
    assert KEPT_GOING.to_json() == {
        "decision": TurnEndDecision.BLOCK,
        "reason": KEPT_GOING.reason,
    }


def test_the_plugin_runs_the_turn_end_when_a_turn_ends():
    """
    The plugin registers the turn's end as its hook on the Stop event.
    """
    assert PackageModuleCommand(
        basstler.playbook.turn_end
    ).command_line in registered_hook_commands(HookEvent.STOP)


# %% run as Claude Code runs it


def test_the_turn_end_run_as_its_module_asks_about_a_failure_once(tmp_path: Path):
    """
    Run three times as Claude Code runs it, the failing step, whose message changes on
    every run, keeps the first turn going with its error and lets the later ones end.
    """
    project_root = project_with_playbook(
        tmp_path, PlaybookSnippet.FAILING_TURN_END_STEP
    )
    hook_input = TextFile(DatasetLocation.TURN_AWAITING_NO_SUBAGENT).read()
    printed = [
        run_hook_module(basstler.playbook.turn_end, project_root, hook_input).stdout
        for _ in range(3)
    ]
    assert [json.loads(printed[0])["decision"], *printed[1:]] == [
        TurnEndDecision.BLOCK,
        "",
        "",
    ]
