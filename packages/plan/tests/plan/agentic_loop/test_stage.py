"""
Tests for :mod:`basstler.plan.agentic_loop.stage`: which session a finished stage starts.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from basstler.plan.agentic_loop.exceptions import NoBranchCheckedOutError
from basstler.plan.agentic_loop.settings import LoopSettings
from basstler.plan.agentic_loop.stage import (
    AgenticLoop,
    ChangesCompletion,
    LoopEnd,
    LoopPullRequest,
    LoopStage,
    LoopStep,
    NextSession,
    PendingSessions,
    ReviewCompletion,
    StageCompletion,
)
from basstler.plan.skills import PlanItemResolveSkill, PlanItemReviewSkill

from basstler_testing.scratch_repository import ScratchRepository
from .conftest import LOOP_PULL_REQUEST, session_on_pull_request

# %% the successor of each finished stage

MAXIMUM_REVIEW_ROUNDS = 2
"""
The rounds the loop allows in these tests.
"""


@pytest.mark.parametrize(
    ("completion", "successor"),
    [
        (
            ChangesCompletion(pull_request=LOOP_PULL_REQUEST, review_round=0),
            session_on_pull_request(LoopStage.REVIEW, 1),
        ),
        (
            ReviewCompletion(
                pull_request=LOOP_PULL_REQUEST, review_round=1, findings=3
            ),
            session_on_pull_request(LoopStage.RESOLVE, 1),
        ),
        (
            ReviewCompletion(
                pull_request=LOOP_PULL_REQUEST, review_round=1, findings=0
            ),
            LoopEnd.NOTHING_FOUND,
        ),
        (
            ChangesCompletion(pull_request=LOOP_PULL_REQUEST, review_round=1),
            session_on_pull_request(LoopStage.REVIEW, 2),
        ),
        (
            ChangesCompletion(
                pull_request=LOOP_PULL_REQUEST, review_round=MAXIMUM_REVIEW_ROUNDS
            ),
            LoopEnd.ROUNDS_USED_UP,
        ),
    ],
    ids=[
        "a kickoff starts the first review",
        "a review with findings starts their resolve",
        "a review without findings ends the loop",
        "a resolve starts the next review",
        "the resolve of the last round ends the loop",
    ],
)
def test_a_finished_stage_starts_its_successor(
    completion: StageCompletion, successor: NextSession | LoopEnd
):
    """
    Each finished stage starts the stage after it, or ends the loop.
    """
    loop = AgenticLoop(
        settings=LoopSettings(enabled=True, maximum_review_rounds=MAXIMUM_REVIEW_ROUNDS)
    )
    assert loop.successor(completion=completion) == successor


@pytest.mark.parametrize(
    ("enabled", "requested", "successor"),
    [
        (False, None, LoopEnd.TURNED_OFF),
        (True, False, LoopEnd.TURNED_OFF),
        (
            False,
            True,
            session_on_pull_request(LoopStage.REVIEW, 1, loop_requested=True),
        ),
    ],
    ids=[
        "the setting off starts nothing",
        "a run asking for it off overrides the setting",
        "a run asking for it on overrides the setting",
    ],
)
def test_a_run_s_request_outranks_the_setting(
    enabled: bool, requested: bool | None, successor: NextSession | LoopEnd
):
    """
    A run's ``--loop`` or ``--no-loop`` decides over the user's setting.
    """
    loop = AgenticLoop(settings=LoopSettings(enabled=enabled), requested=requested)
    assert (
        loop.successor(
            completion=ChangesCompletion(pull_request=LOOP_PULL_REQUEST, review_round=0)
        )
        == successor
    )


def test_a_step_holds_either_the_session_or_why_there_is_none():
    """
    A printed step holds the successor under the key that says what it is.
    """
    session = session_on_pull_request(LoopStage.REVIEW, 1)
    assert (
        LoopStep.from_successor(successor=session),
        LoopStep.from_successor(successor=LoopEnd.NOTHING_FOUND),
    ) == (LoopStep(next_session=session), LoopStep(loop_end=LoopEnd.NOTHING_FOUND))


# %% the next session's first message


@pytest.mark.parametrize(
    ("stage", "skill"),
    [
        (LoopStage.REVIEW, PlanItemReviewSkill),
        (LoopStage.RESOLVE, PlanItemResolveSkill),
    ],
)
def test_the_prompt_invokes_the_stage_s_skill_on_the_pull_request(stage, skill):
    """
    The prompt names the stage's skill, the pull request and its round, and leaves
    whether the loop is on to the user's setting when that session finishes.
    """
    session = session_on_pull_request(stage, 2)
    assert session.prompt == f"/{skill.skill_name} {LOOP_PULL_REQUEST.number} round=2"


def test_a_loop_the_run_asked_for_is_asked_for_in_the_next_session():
    """
    ``loop=on`` reaches the sessions after the run that said it.
    """
    session = session_on_pull_request(LoopStage.RESOLVE, 2, loop_requested=True)
    assert session.prompt == (
        f"/{PlanItemResolveSkill.skill_name} {LOOP_PULL_REQUEST.number} round=2 loop=on"
    )


# %% the session waiting for the turn's end


def test_a_recorded_session_is_taken_once(loop_checkout: ScratchRepository):
    """
    Taking the session forgets it, so a second turn's end starts nothing.
    """
    pending = PendingSessions(git=loop_checkout.git)
    session = session_on_pull_request(LoopStage.RESOLVE, 1)

    pending.record(session=session)

    assert (pending.take(), pending.take()) == (session, None)


def test_a_session_is_taken_only_in_a_checkout_of_its_branch(
    loop_checkout: ScratchRepository,
):
    """
    Another worktree's turn end leaves the session to the checkout it works in.
    """
    pending = PendingSessions(git=loop_checkout.git)
    session = session_on_pull_request(LoopStage.REVIEW, 1)
    pending.record(session=session)

    loop_checkout.run_git("switch", "--quiet", "--create", "claude/other-item")
    taken_elsewhere = pending.take()
    loop_checkout.run_git("switch", "--quiet", LOOP_PULL_REQUEST.branch)

    assert (taken_elsewhere, pending.take()) == (None, session)


def test_two_branches_each_keep_their_session(loop_checkout: ScratchRepository):
    """
    A session recorded for one branch does not replace another's.
    """
    pending = PendingSessions(git=loop_checkout.git)
    session = session_on_pull_request(LoopStage.REVIEW, 1)
    pending.record(session=session)
    pending.record(session=replace(session, branch="claude/other-item"))
    assert pending.take() == session


# %% the pull request of a checkout


def test_a_checkout_of_no_branch_has_no_loop_pull_request(
    loop_checkout: ScratchRepository,
):
    """
    A detached checkout is refused: its next session would have no branch to work on.
    """
    loop_checkout.run_git("switch", "--quiet", "--detach")
    with pytest.raises(NoBranchCheckedOutError):
        LoopPullRequest.checked_out(
            git=loop_checkout.git, number=LOOP_PULL_REQUEST.number
        )
