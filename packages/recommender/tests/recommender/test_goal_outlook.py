"""
Tests for basstler.recommender.goal_outlook: whether what the owner aims at is ready in
time, and which step comes next.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest

from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.commitments import Commitment, Commitments
from basstler.recommender.exceptions import (
    GoalFitsPlannedPaceOnly,
    GoalNoLongerFits,
    GoalPiecesNotFound,
    GoalWaitsForOtherWork,
)
from basstler.recommender.goal_outlook import GoalOutlook, GoalReview
from basstler.recommender.goals import Goal, GoalFit, Goals, GoalState, WorkResult
from basstler.recommender.observations import (
    DateMeaning,
    ObservationCertainty,
    Observations,
    ObservedDate,
    ObservedSource,
    ObservedEnd,
    ObservedWork,
)
from basstler.recommender.private_inputs import (
    Correction,
    Corrections,
    SetAsideReason,
    SettingAside,
    WorkDone,
    WorkLog,
)
from basstler.recommender.weekly_ledger import WeeklyLedger, WeeklyRhythm
from basstler.recommender.work_state import WorkState

from basstler_testing.manifest_builders import manifest_item

from .ranked_work_builders import (
    REPOSITORY,
    daily_list_policy,
    item_reference,
    open_tasks,
)

MONDAY = date(2030, 1, 21)
"""
The day everything is looked at, the first of its week.
"""

NEXT_FRIDAY = date(2030, 2, 1)
"""
The last day of ten working days from :data:`MONDAY`, which hold thirty points of the
thesis.
"""

NOW = datetime(2030, 1, 21, 8, tzinfo=UTC)
"""
The moment the plans were read.
"""

# %% builders


def goal(*works: str, identifier: str = "defence", **fields: Any) -> Goal:
    """
    :param works: The items it takes.
    :param identifier: Its short name.
    :param fields: What else is said of it.
    :return: A goal of the thesis, due on :data:`NEXT_FRIDAY` unless *fields* say.
    """
    given = {"deadline": NEXT_FRIDAY, "focus_area_name": "thesis", **fields}
    return Goal(
        identifier=identifier,
        title=identifier,
        works=tuple(item_reference(work) for work in works),
        **given,
    )


def review(
    *items: dict,
    goals: tuple[Goal, ...] = (),
    work_done: tuple[WorkDone, ...] = (),
    **inputs: Any,
) -> GoalReview:
    """
    :param items: The open items of the plan, as its manifest writes them.
    :param goals: The owner's goals.
    :param work_done: Their work log.
    :param inputs: Their other private inputs.
    :return: How their goals stand on :data:`MONDAY`.
    """
    policy = daily_list_policy()
    knowledge = OwnerKnowledge(
        goals=Goals(goals=goals), work_log=WorkLog(work_done=work_done), **inputs
    )
    return GoalReview.from_assessed(
        knowledge=knowledge,
        tasks=knowledge.assess(tasks=open_tasks(*items), policy=policy, day=MONDAY),
        ledger=WeeklyLedger(
            policy=policy, day=MONDAY, work_done=work_done, rhythm=WeeklyRhythm()
        ),
    )


def outlook(*items: dict, works: tuple[str, ...], **inputs: Any) -> GoalOutlook:
    """
    :param items: The open items of the plan, as its manifest writes them.
    :param works: The items the only goal takes.
    :param inputs: The owner's other private inputs.
    :return: How that goal stands.
    """
    (only,) = review(*items, goals=(goal(*works),), **inputs).outlooks
    return only


def large_items(count: int) -> dict[str, dict]:
    """
    :param count: How many.
    :return: As many items of four points each, by name.
    """
    return {
        name: manifest_item(name, size="L")
        for name in (f"part-{number}" for number in range(count))
    }


def seen(identifier: str, **fields: Any) -> Observations:
    """
    :param identifier: An item that is no task now.
    :param fields: What was seen of it.
    :return: A look that read its plan.
    """
    return Observations(
        made_at=NOW,
        sources=(ObservedSource(name=REPOSITORY.full_name, read_at=NOW),),
        works=(ObservedWork(work=item_reference(identifier), **fields),),
    )


def end(reason: SetAsideReason) -> ObservedEnd:
    """
    :param reason: What became of the work.
    :return: A certain sign of it.
    """
    return ObservedEnd(
        state=reason,
        certainty=ObservationCertainty.CERTAIN,
        proof_text="Its plan says so.",
        seen_at=MONDAY,
    )


def due(deadline: date) -> Corrections:
    """
    :param deadline: A day the owner gives.
    :return: The item ``write`` due then.
    """
    return Corrections(
        corrections=(Correction(work=item_reference("write"), deadline=deadline),)
    )


# %% what is open


def test_open_points_count_all_open_work_and_ready_points_what_can_start():
    """
    The second waits for a review, the third is not sized and counts as the other does.
    """
    stands = outlook(
        manifest_item("write", size="M"),
        manifest_item("unsized"),
        works=("write", "check", "unsized"),
        observations=seen("check", size="S"),
    )

    assert (stands.open_points, stands.ready_points, stands.unsized_count) == (5, 4, 1)


@pytest.mark.parametrize(
    ("inputs", "open_points", "not_found_count"),
    [
        ({"observations": seen("piece", end=end(SetAsideReason.FINISHED))}, 0, 0),
        ({"observations": seen("piece", end=end(SetAsideReason.DEFERRED))}, 2, 0),
        ({"observations": seen("piece")}, 2, 0),
        ({}, 0, 1),
        (
            {
                "corrections": Corrections(
                    corrections=(
                        Correction(
                            work=item_reference("piece"),
                            set_aside=SettingAside(
                                reason=SetAsideReason.HANDED_OVER,
                                explanation="Someone else writes it.",
                            ),
                        ),
                    )
                )
            },
            0,
            0,
        ),
        (
            {
                "work_done": (
                    WorkDone(
                        focus_area_name="thesis",
                        day=MONDAY,
                        points=2,
                        work=item_reference("piece"),
                    ),
                )
            },
            0,
            0,
        ),
    ],
    ids=[
        "seen finished",
        "seen put off",
        "seen open",
        "never seen",
        "handed over by the owner",
        "logged as done",
    ],
)
def test_a_piece_that_is_no_task_counts_by_what_became_of_it(
    inputs: dict[str, Any], open_points: int, not_found_count: int
):
    """
    Work put off still has to be done, and work nothing is known of is not called done.
    """
    stands = outlook(works=("piece",), **inputs)

    assert (stands.open_points, stands.not_found_count) == (
        open_points,
        not_found_count,
    )


def test_a_finished_piece_of_a_plan_that_could_not_be_read_is_not_known():
    """
    What was seen earlier is no proof.
    """
    earlier = seen("piece", end=end(SetAsideReason.FINISHED))
    unread = Observations(
        made_at=NOW,
        sources=(
            ObservedSource(
                name=REPOSITORY.full_name, read_at=NOW, problem="it did not answer"
            ),
        ),
        works=earlier.works,
    )

    assert outlook(works=("piece",), observations=unread).not_found_count == 1


# %% whether it fits


@pytest.mark.parametrize(
    ("count", "fits", "slack_days", "start_by"),
    [
        (6, GoalFit.YES, 2, date(2030, 1, 23)),
        (8, GoalFit.NO, -1, date(2030, 1, 18)),
    ],
)
def test_a_goal_fits_while_its_open_work_takes_no_more_than_the_days_left(
    count: int, fits: GoalFit, slack_days: int, start_by: date
):
    """
    Three points a day: 24 take eight of the ten days, 32 take eleven.
    """
    items = large_items(count)
    stands = outlook(*items.values(), works=tuple(items))

    assert (stands.fits, stands.slack_days, stands.start_by) == (
        fits,
        slack_days,
        start_by,
    )


def test_the_reserve_is_kept_free():
    """
    Three of the ten days are kept, so eight days of work no longer fit.
    """
    items = large_items(6)
    (stands,) = review(*items.values(), goals=(goal(*items, reserve_days=3),)).outlooks

    assert (stands.fits, stands.start_by) == (GoalFit.NO, date(2030, 1, 18))


def test_a_goal_is_tight_when_only_the_planned_pace_brings_it_there():
    """
    Two points a day over the last two weeks, where the plan has three.
    """
    items = large_items(6)
    stands = outlook(
        *items.values(),
        works=tuple(items),
        work_done=tuple(
            WorkDone(
                focus_area_name="thesis", day=MONDAY - timedelta(weeks=weeks), points=10
            )
            for weeks in (1, 2)
        ),
    )

    assert (stands.pace.measured, stands.fits) == (2, GoalFit.TIGHT)


def test_a_few_logged_days_say_nothing_of_the_real_pace():
    """
    The log begins last Friday.
    """
    stands = outlook(
        manifest_item("write"),
        works=("write",),
        work_done=(
            WorkDone(
                focus_area_name="thesis", day=MONDAY - timedelta(days=3), points=1
            ),
        ),
    )

    assert (stands.pace.measured, stands.fits) == (None, GoalFit.YES)


def test_what_the_same_area_has_due_earlier_comes_first():
    """
    24 points due before the goal's own 8 leave too little time for them; a goal of
    another area does not wait for them.
    """
    items = large_items(8)
    earlier, later, other = review(
        *items.values(),
        goals=(
            goal("part-6", "part-7", identifier="later"),
            goal(
                *list(items)[:6],
                identifier="earlier",
                deadline=NEXT_FRIDAY - timedelta(days=1),
            ),
            goal("part-7", identifier="other", focus_area_name="teaching"),
        ),
    ).outlooks

    assert (later.points_due_earlier, later.fits) == (24, GoalFit.NO)
    assert (earlier.points_due_earlier, other.points_due_earlier) == (0, 0)


def test_only_active_goals_and_results_with_a_day_are_looked_at():
    """
    A result wanted by a day is an aim of one piece.
    """
    wanted = Commitment(
        work=item_reference("write"),
        result=WorkResult.DEMO,
        result_text="a film of it",
        day=NEXT_FRIDAY,
        given_at=NOW,
    )
    outlooks = review(
        manifest_item("write", size="S"),
        goals=(
            goal(identifier="undecided", state=GoalState.UNDECIDED),
            goal(identifier="dropped", state=GoalState.DROPPED),
        ),
        commitments=Commitments(works=(wanted,)),
    ).outlooks

    assert [(stands.aim.title, stands.open_points) for stands in outlooks] == [
        ("a film of it", 1)
    ]


# %% an idea with a day


@pytest.mark.parametrize(
    ("deadline", "state"),
    [
        (date(2030, 2, 5), WorkState.AIMED),
        (date(2030, 2, 6), WorkState.IDEA),
        (MONDAY - timedelta(days=1), WorkState.IDEA),
    ],
    ids=["has to start in 14 days", "in 15 days", "day over"],
)
def test_an_idea_with_a_day_is_aimed_once_it_has_to_start_soon(
    deadline: date, state: WorkState
):
    """
    Four points take two working days at three points a day.
    """
    (task,) = review(
        manifest_item("write", size="L", focus="thesis"), corrections=due(deadline)
    ).tasks

    assert task.state is state


def test_the_measured_pace_decides_when_an_idea_has_to_start():
    """
    At two points a week, four points take ten working days.
    """
    (task,) = review(
        manifest_item("write", size="L", focus="thesis"),
        corrections=due(date(2030, 2, 15)),
        work_done=(
            WorkDone(
                focus_area_name="thesis", day=MONDAY - timedelta(weeks=1), points=2
            ),
        ),
    ).tasks

    assert task.state is WorkState.AIMED


def test_a_day_only_a_sentence_names_aims_at_nothing():
    """
    The owner is asked about it first.
    """
    likely = ObservedDate(
        day=MONDAY + timedelta(days=3),
        meaning=DateMeaning.DEADLINE,
        text="The booth opens on Thursday.",
        certainty=ObservationCertainty.LIKELY,
    )
    (task,) = review(
        manifest_item("write"), observations=seen("write", dates=(likely,))
    ).tasks

    assert task.state is WorkState.IDEA


# %% what the owner is told


def test_a_goal_that_does_not_fit_says_how_much_does():
    """
    30 of the 32 points.
    """
    items = large_items(8)
    stands = outlook(*items.values(), works=tuple(items))

    assert list(stands.findings()) == [
        GoalNoLongerFits(
            title="defence", deadline=NEXT_FRIDAY, open_points=32, points_that_fit=30
        )
    ]


def test_a_tight_goal_names_both_paces():
    """
    Two points a day where the plan has three.
    """
    items = large_items(6)
    stands = outlook(
        *items.values(),
        works=tuple(items),
        work_done=(
            WorkDone(
                focus_area_name="thesis", day=MONDAY - timedelta(weeks=1), points=10
            ),
        ),
    )

    assert list(stands.findings()) == [
        GoalFitsPlannedPaceOnly(
            title="defence", deadline=NEXT_FRIDAY, planned_pace=3, real_pace=2
        )
    ]


def test_a_goal_whose_open_work_waits_and_whose_pieces_are_missing_says_both():
    """
    One piece is open and no task, one was never seen, so it is not called fitting.
    """
    stands = outlook(works=("check", "unheard-of"), observations=seen("check"))

    assert stands.fits is None
    assert list(stands.findings()) == [
        GoalWaitsForOtherWork(title="defence"),
        GoalPiecesNotFound(title="defence", piece_count=1),
    ]


# %% the next step


def test_the_goal_with_the_least_slack_gives_the_next_step_in_its_own_order():
    """
    The later goal has more left to do, and names its second item first.
    """
    items = large_items(6)
    goals = review(
        *items.values(),
        goals=(
            goal("part-0", identifier="near", focus_area_name="teaching"),
            goal(
                "part-5",
                "part-2",
                "part-3",
                "part-4",
                "part-1",
                identifier="far",
                deadline=NEXT_FRIDAY + timedelta(days=3),
            ),
        ),
    )

    assert [
        task.work_reference for task in goals.next_steps_among(tasks=goals.tasks)
    ] == [item_reference(f"part-{number}") for number in (5, 2, 3, 4, 1, 0)]
