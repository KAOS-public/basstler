"""
Tests for :mod:`basstler.plan.agentic_loop.command_line` and
:mod:`basstler.plan.agentic_loop.stop_hook`: recording a finished stage, and starting
its successor when the turn ends.
"""

from __future__ import annotations

import shlex

import pytest
from cyclopts import MissingArgumentError

from basstler.environment import EnvironmentFlag
from basstler.locations import ClaudeCodeVariable
from basstler.plan.agentic_loop.command_line import (
    agentic_loop_app,
    finish_changes,
    finish_review,
    turn_off,
    turn_on,
)
from basstler.plan.agentic_loop.session_start import CloudSessionRequest
from basstler.plan.agentic_loop.settings import LoopSettings, LoopSettingsStore
from basstler.plan.agentic_loop.stage import LoopStage, PendingSessions
from basstler.plan.agentic_loop.stop_hook import NextSessionStartStep
from basstler.plan.kickoff_review import OwedReview
from basstler.playbook.turn_end import ContinuedTurn, EndingTurn

from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.constants.stack import RemoteName
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.plugin_hooks import ending_turn
from basstler_testing.scratch_repository import ScratchRepository
from .conftest import LOOP_PULL_REQUEST, session_on_pull_request

# %% fixtures


@pytest.fixture
def entered_checkout(
    loop_checkout: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> ScratchRepository:
    """
    :return: :func:`loop_checkout`, as the directory the commands run in.
    """
    monkeypatch.chdir(loop_checkout.project_root)
    return loop_checkout


@pytest.fixture
def quiet_turn() -> EndingTurn:
    """
    :return: A turn ending with no agent running in the background.
    """
    return ending_turn(DatasetLocation.TURN_AWAITING_NO_SUBAGENT)


def pending_session(checkout: ScratchRepository):
    """
    :return: The session the checkout's finished stage recorded, taken.
    """
    return PendingSessions(git=checkout.git).take()


# %% the setting


def test_turning_the_loop_on_pushes_the_rounds(entered_checkout: ScratchRepository):
    """
    The setting read back is on, with the rounds asked for.
    """
    turn_on(rounds=5)
    store = LoopSettingsStore.from_project_root(
        project_root=entered_checkout.project_root
    )
    assert store.read() == LoopSettings(enabled=True, maximum_review_rounds=5)


def test_turning_the_loop_off_keeps_the_rounds(entered_checkout: ScratchRepository):
    """
    Turning it off changes nothing but whether it is on.
    """
    turn_on(rounds=5)
    turn_off()
    store = LoopSettingsStore.from_project_root(
        project_root=entered_checkout.project_root
    )
    assert store.read() == LoopSettings(enabled=False, maximum_review_rounds=5)


# %% finished stages


def test_a_kickoff_with_the_loop_on_records_the_first_review(
    entered_checkout: ScratchRepository,
):
    """
    The first review of the checked-out pull request waits for the turn's end.
    """
    turn_on()
    finish_changes(pull_request_number=LOOP_PULL_REQUEST.number, review_round=0)
    assert pending_session(entered_checkout) == session_on_pull_request(
        LoopStage.REVIEW, 1
    )


def test_the_request_a_kickoff_ends_with_hands_over_to_the_loop(
    entered_checkout: ScratchRepository,
):
    """
    The command the kickoff's review request names records the first review.
    """
    turn_on()
    owed = OwedReview(
        branch=LOOP_PULL_REQUEST.branch,
        base_branch=ScratchBranch.WORK,
        remote=RemoteName.ORIGIN,
        pull_request_number=LOOP_PULL_REQUEST.number,
    )
    command = owed.review_request.partition("plan.agentic_loop ")[2].partition("`")[0]
    agentic_loop_app(shlex.split(command), result_action="return_value")
    assert pending_session(entered_checkout) == session_on_pull_request(
        LoopStage.REVIEW, 1
    )


def test_a_kickoff_with_the_loop_off_records_nothing(
    entered_checkout: ScratchRepository,
):
    """
    With no setting, the loop is off and no session waits.
    """
    finish_changes(pull_request_number=LOOP_PULL_REQUEST.number, review_round=0)
    assert pending_session(entered_checkout) is None


def test_a_resolve_that_does_not_say_its_round_is_refused(
    entered_checkout: ScratchRepository,
):
    """
    Without its round, the loop would count from the first review again and never end.
    """
    turn_on()
    with pytest.raises(MissingArgumentError):
        agentic_loop_app(
            ["finish-changes", "--pull-request-number", str(LOOP_PULL_REQUEST.number)],
            exit_on_error=False,
            print_error=False,
        )
    assert pending_session(entered_checkout) is None


def test_a_review_asked_to_loop_records_its_resolve(
    entered_checkout: ScratchRepository,
):
    """
    ``--loop`` starts the resolve though the setting is off.
    """
    finish_review(
        pull_request_number=LOOP_PULL_REQUEST.number,
        review_round=1,
        findings=2,
        loop=True,
    )
    assert pending_session(entered_checkout) == session_on_pull_request(
        LoopStage.RESOLVE, 1, loop_requested=True
    )


# %% the turn's end


def test_the_turn_s_end_starts_the_recorded_cloud_session(
    entered_checkout: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
    quiet_turn: EndingTurn,
):
    """
    The hook asks the cloud session to start the recorded one, and forgets it.
    """
    monkeypatch.setenv(ClaudeCodeVariable.REMOTE, EnvironmentFlag.TRUE)
    session = session_on_pull_request(LoopStage.REVIEW, 1)
    PendingSessions(git=entered_checkout.git).record(session=session)

    answer = NextSessionStartStep().run(
        project_root=entered_checkout.project_root, turn=quiet_turn
    )

    assert (answer, pending_session(entered_checkout)) == (
        ContinuedTurn(reason=CloudSessionRequest(session=session).render()),
        None,
    )


def test_a_turn_s_end_without_a_recorded_session_starts_none(
    entered_checkout: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
    quiet_turn: EndingTurn,
):
    """
    A turn that finished no stage ends as it would without the hook.
    """
    monkeypatch.setenv(ClaudeCodeVariable.REMOTE, EnvironmentFlag.TRUE)
    answer = NextSessionStartStep().run(
        project_root=entered_checkout.project_root, turn=quiet_turn
    )
    assert answer is None


def test_a_turn_waiting_for_an_agent_leaves_the_session_for_a_later_end(
    entered_checkout: ScratchRepository,
):
    """
    An agent still at work may change the pull request the next session reads.
    """
    session = session_on_pull_request(LoopStage.REVIEW, 1)
    PendingSessions(git=entered_checkout.git).record(session=session)

    answer = NextSessionStartStep().run(
        project_root=entered_checkout.project_root,
        turn=ending_turn(DatasetLocation.TURN_AWAITING_SUBAGENT),
    )

    assert (answer, pending_session(entered_checkout)) == (None, session)
