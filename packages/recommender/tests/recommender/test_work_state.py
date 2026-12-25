"""
Tests for basstler.recommender.work_state: how far open work is from an end, and what
takes it off the list.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest

from basstler.plan.model import ItemStatus
from basstler.recommender.absence import AbsenceReason
from basstler.recommender.assessed_task import AssessedTask, OwnerKnowledge
from basstler.recommender.commitments import (
    Commitment,
    Commitments,
    Verdict,
    Verdicts,
)
from basstler.recommender.extra_work import ExtraWork, ExtraWorks
from basstler.recommender.goals import Goal, Goals, GoalState, WorkResult
from basstler.recommender.observations import (
    ObservationCertainty,
    Observations,
    ObservedEnd,
    ObservedWork,
)
from basstler.recommender.private_inputs import (
    Correction,
    Corrections,
    EvidenceBasis,
    SetAsideReason,
)
from basstler.recommender.work_state import WorkState
from basstler.recommender.work_task import WorkActivity

from basstler_testing.manifest_builders import manifest_item

from .ranked_work_builders import (
    PULL_REQUEST_NUMBER,
    daily_list_policy,
    item_reference,
    open_tasks,
)

TODAY = date(2030, 1, 21)
"""
The day everything is looked at.
"""

NOW = datetime(2030, 1, 21, 8, tzinfo=UTC)
"""
The moment the owner said what they said.
"""

# %% builders


def assessed(knowledge: OwnerKnowledge, **entries: Any) -> AssessedTask:
    """
    :param knowledge: What the owner's private inputs say.
    :param entries: What the manifest says of the item besides its name.
    :return: What becomes of the item ``piece``.
    """
    (task,) = knowledge.assess(
        tasks=open_tasks(manifest_item("piece", **entries)),
        policy=daily_list_policy(),
        day=TODAY,
    )
    return task


def with_goal(**fields: Any) -> OwnerKnowledge:
    """
    :param fields: The goal's fields besides those every goal has.
    :return: An owner with that goal, which ``piece`` belongs to.
    """
    return OwnerKnowledge(goals=Goals(goals=(goal_of_piece(**fields),)))


def goal_of_piece(**fields: Any) -> Goal:
    """
    :param fields: The goal's fields besides those every goal has.
    :return: A goal ``piece`` belongs to.
    """
    given = {"identifier": "defence", "state": GoalState.ACTIVE, **fields}
    return Goal(
        title="the defence",
        focus_area_name="thesis",
        deadline=TODAY + timedelta(days=60),
        works=(item_reference("piece"),),
        **given,
    )


def observed(**fields: Any) -> OwnerKnowledge:
    """
    :param fields: What was seen of ``piece``.
    :return: An owner who knows only that.
    """
    return OwnerKnowledge(
        observations=Observations(
            made_at=NOW,
            works=(ObservedWork(work=item_reference("piece"), **fields),),
        )
    )


def ended(
    certainty: ObservationCertainty, *, reason: SetAsideReason = SetAsideReason.FINISHED
) -> OwnerKnowledge:
    """
    :param certainty: How sure the sign is.
    :param reason: What became of the work.
    :return: An owner for whom ``piece`` was seen to be over today.
    """
    return observed(
        end=ObservedEnd(
            state=reason,
            certainty=certainty,
            proof_text="Its code is there.",
            seen_at=TODAY,
        )
    )


def committed(*, day: date | None) -> Commitments:
    """
    :param day: The day the result is wanted by.
    :return: A commitment about ``piece``.
    """
    return Commitments(
        works=(
            Commitment(
                work=item_reference("piece"),
                result=WorkResult.DEMO,
                day=day,
                given_at=NOW,
            ),
        )
    )


def extra_work(*, activity: WorkActivity) -> ExtraWork:
    """
    :param activity: What the owner does.
    :return: Work no plan holds.
    """
    return ExtraWork(
        identifier="extra",
        title="Extra",
        focus_area_name="thesis",
        activity=activity,
        effort_points=1,
        why="It is needed.",
        basis=EvidenceBasis.OPINION,
        benefits={},
    )


# %% the states


@pytest.mark.parametrize(
    ("knowledge", "state"),
    [
        (OwnerKnowledge(), WorkState.IDEA),
        (observed(), WorkState.IDEA),
        (observed(is_started=True), WorkState.HALF_FINISHED),
        (with_goal(), WorkState.AIMED),
        (with_goal(state=GoalState.DROPPED), WorkState.IDEA),
        (OwnerKnowledge(commitments=committed(day=TODAY)), WorkState.AIMED),
        (OwnerKnowledge(commitments=committed(day=None)), WorkState.IDEA),
    ],
    ids=[
        "nothing known",
        "seen and not begun",
        "seen and begun",
        "of an active goal",
        "of a dropped goal",
        "a result by a day",
        "a result without a day",
    ],
)
def test_a_planned_piece_of_work_is_aimed_begun_or_an_idea(
    knowledge: OwnerKnowledge, state: WorkState
):
    """
    Its plan says that nobody began it.
    """
    assert assessed(knowledge).state is state


def test_work_with_an_open_pull_request_is_half_finished():
    """
    Whether or not anything was observed of it.
    """
    task = assessed(
        OwnerKnowledge(),
        status=ItemStatus.IN_PROGRESS.value,
        pull_request_number=PULL_REQUEST_NUMBER,
    )

    assert task.state is WorkState.HALF_FINISHED


@pytest.mark.parametrize(
    ("activity", "state"),
    [
        (WorkActivity.DECIDE, WorkState.HALF_FINISHED),
        (WorkActivity.REVIEW, WorkState.HALF_FINISHED),
        (WorkActivity.WRITE, WorkState.IDEA),
        (WorkActivity.READ, WorkState.IDEA),
        (WorkActivity.EXPERIMENT, WorkState.IDEA),
    ],
)
def test_extra_work_is_an_idea_unless_it_helps_something_begun_to_end(
    activity: WorkActivity, state: WorkState
):
    """
    A decision and a review are about something that exists.
    """
    extra = extra_work(activity=activity)
    knowledge = OwnerKnowledge(extra_work=ExtraWorks(works=(extra,)))
    (task,) = knowledge.assess(
        tasks=knowledge.extra_work.tasks, policy=daily_list_policy(), day=TODAY
    )

    assert task.state is state


def test_a_goal_names_extra_work_as_a_plan_item():
    """
    By ``extra:`` and its name.
    """
    goals = Goals.from_json(
        data={
            "goals": [
                {
                    "id": "defence",
                    "title": "the defence",
                    "area": "thesis",
                    "deadline": "2030-03-29",
                    "works": ["extra:extra"],
                }
            ]
        }
    )
    knowledge = OwnerKnowledge(
        goals=goals,
        extra_work=ExtraWorks(works=(extra_work(activity=WorkActivity.READ),)),
    )
    (task,) = knowledge.assess(
        tasks=knowledge.extra_work.tasks, policy=daily_list_policy(), day=TODAY
    )

    assert (task.state, task.goals) == (WorkState.AIMED, goals.goals)


# %% what ends or holds work


def test_work_certainly_over_is_never_listed_and_probably_over_work_is():
    """
    The second is asked about instead.
    """
    certain, likely = (assessed(ended(certainty)) for certainty in ObservationCertainty)

    assert (certain.set_aside_reason, likely.set_aside_reason) == (
        SetAsideReason.FINISHED,
        None,
    )
    assert likely.observed_end.proof_text == "Its code is there."


@pytest.mark.parametrize(
    ("days_later", "is_over"),
    [(-1, True), (0, False), (1, False)],
    ids=["said before it was seen", "said that day", "said later"],
)
def test_the_owner_saying_that_work_is_open_wins_over_what_was_seen_until_then(
    days_later: int, is_over: bool
):
    """
    A sign seen afterwards counts again.
    """
    knowledge = replace(
        ended(ObservationCertainty.CERTAIN),
        corrections=Corrections(
            corrections=(
                Correction(
                    work=item_reference("piece"),
                    still_open_on=TODAY + timedelta(days=days_later),
                ),
            )
        ),
    )

    assert assessed(knowledge).is_never_listed is is_over


@pytest.mark.parametrize(
    ("knowledge", "reason"),
    [
        (with_goal(), None),
        (with_goal(state=GoalState.UNDECIDED), AbsenceReason.GOAL_UNDECIDED),
        (with_goal(state=GoalState.DROPPED), AbsenceReason.GOAL_DROPPED),
        (
            replace(
                with_goal(state=GoalState.DROPPED),
                commitments=committed(day=TODAY),
            ),
            None,
        ),
        (
            OwnerKnowledge(
                goals=Goals(
                    goals=(
                        goal_of_piece(identifier="old", state=GoalState.DROPPED),
                        goal_of_piece(identifier="new"),
                    )
                )
            ),
            None,
        ),
        (
            OwnerKnowledge(
                verdicts=Verdicts(
                    works=(
                        Verdict(
                            work=item_reference("piece"),
                            text="Nobody needs it.",
                            given_at=NOW,
                        ),
                    )
                )
            ),
            AbsenceReason.CLOSED_WITH_VERDICT,
        ),
    ],
    ids=[
        "goal active",
        "goal undecided",
        "goal dropped",
        "goal dropped, result wanted all the same",
        "one goal dropped and one active",
        "closed with a verdict",
    ],
)
def test_goals_and_verdicts_keep_work_off_the_list(
    knowledge: OwnerKnowledge, reason: AbsenceReason | None
):
    """
    Each for its own reason, and only while nothing active aims at the work.
    """
    assert assessed(knowledge).absence_reason is reason


def test_the_day_a_result_is_wanted_by_is_the_works_deadline():
    """
    Unless the work is due earlier.
    """
    wanted_by = TODAY + timedelta(days=20)
    knowledge = OwnerKnowledge(commitments=committed(day=wanted_by))
    due_earlier = replace(
        knowledge,
        corrections=Corrections(
            corrections=(Correction(work=item_reference("piece"), deadline=TODAY),)
        ),
    )

    assert (assessed(knowledge).deadline, assessed(due_earlier).deadline) == (
        wanted_by,
        TODAY,
    )
