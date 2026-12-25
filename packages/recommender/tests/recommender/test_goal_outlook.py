"""
Tests for basstler.recommender.goal_outlook: whether what the owner aims at is ready in
time, and which step comes next.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest

from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.commitments import Commitment, Commitments
from basstler.recommender.exceptions import (
    GoalFitsPlannedPaceOnly,
    GoalNoLongerFits,
    GoalPaceFinding,
    GoalPaceNotKnown,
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
from basstler.recommender.seen_pull_request import SeenPullRequest
from basstler.recommender.weekly_ledger import WeeklyRhythm
from basstler.recommender.weekly_pace import WeeklyPace
from basstler.recommender.work_reference import WorkReferenceText
from basstler.recommender.work_state import WorkState

from basstler.github.states import RestPullRequestState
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
        policy=policy,
        day=MONDAY,
        rhythm=WeeklyRhythm(),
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


def finished_in_weeks(
    points_by_weeks_ago: dict[int, int], *, area: str = "thesis"
) -> Observations:
    """
    :param points_by_weeks_ago: The points finished on the Friday of each week, by how
        many weeks before :data:`MONDAY` it began, in pieces of one point.
    :param area: The area they were for.
    :return: A look that saw them.
    """
    return Observations(
        made_at=NOW,
        works=tuple(
            ObservedWork(
                work=item_reference(f"{area}-{weeks_ago}-{number}"),
                focus_area_name=area,
                changed_line_count=10,
                end=replace(
                    end(SetAsideReason.FINISHED),
                    seen_at=MONDAY - timedelta(weeks=weeks_ago) + timedelta(days=4),
                ),
            )
            for weeks_ago, points in points_by_weeks_ago.items()
            for number in range(points)
        ),
    )


def every_week(points: int) -> dict[int, int]:
    """
    :param points: The points finished in each of the last eight weeks.
    :return: Them as :func:`finished_in_weeks` takes them.
    """
    return dict.fromkeys(range(1, 9), points)


def open_pull_request() -> SeenPullRequest:
    """
    :return: A pull request that waits to be merged.
    """
    return SeenPullRequest(
        repository=REPOSITORY, number=3, state=RestPullRequestState.OPEN, read_at=NOW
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
    ("finished_a_week", "fits"),
    [(15, GoalFit.YES), (11, GoalFit.TIGHT), (12, GoalFit.YES)],
)
def test_a_goal_fits_when_the_pace_of_the_last_weeks_brings_it_there(
    finished_a_week: int, fits: GoalFit
):
    """
    24 points in two weeks take twelve a week, where the plan has fifteen.
    """
    items = large_items(6)
    stands = outlook(
        *items.values(),
        works=tuple(items),
        observations=finished_in_weeks(every_week(finished_a_week)),
    )

    assert (stands.fits, stands.fits_as_planned) == (fits, True)


@pytest.mark.parametrize(
    ("finished_a_week", "fits"), [(15, GoalFit.NO), (16, GoalFit.YES)]
)
def test_a_goal_too_large_for_the_plan_fits_only_an_area_that_really_goes_faster(
    finished_a_week: int, fits: GoalFit
):
    """
    32 points in two weeks take sixteen a week, where the plan has fifteen.
    """
    items = large_items(8)
    stands = outlook(
        *items.values(),
        works=tuple(items),
        observations=finished_in_weeks(every_week(finished_a_week)),
    )

    assert (stands.fits, stands.fits_as_planned) == (fits, False)


@pytest.mark.parametrize(
    ("count", "slack_days", "start_by"),
    [(6, 2, date(2030, 1, 23)), (8, -1, date(2030, 1, 18))],
)
def test_the_last_day_to_start_is_at_the_planned_pace(
    count: int, slack_days: int, start_by: date
):
    """
    Three points a day: 24 take eight of the ten days, 32 take eleven.
    """
    items = large_items(count)
    stands = outlook(*items.values(), works=tuple(items))

    assert (stands.slack_days, stands.start_by) == (slack_days, start_by)


def test_the_reserve_is_kept_free():
    """
    Three of the ten days are kept, so eight days of work no longer fit.
    """
    items = large_items(6)
    (stands,) = review(*items.values(), goals=(goal(*items, reserve_days=3),)).outlooks

    assert (stands.fits, stands.start_by) == (GoalFit.NO, date(2030, 1, 18))


def test_the_measured_pace_is_the_middle_of_the_last_eight_full_weeks():
    """
    Weeks without finished work count as nothing; this week, the ninth and the work of
    another area do not count.
    """
    weeks = finished_in_weeks({0: 9, 1: 6, 2: 2, 4: 8, 5: 4, 7: 1, 9: 30})
    other = finished_in_weeks({3: 5}, area="tooling")
    stands = outlook(
        manifest_item("write"),
        works=("write",),
        observations=replace(weeks, works=(*weeks.works, *other.works)),
    )

    assert stands.pace.measured_week == WeeklyPace(
        middle=1.5, lowest=0, highest=8, unsized_count=0
    )
    assert stands.finished.pace == WeeklyPace(
        middle=3, lowest=0, highest=8, unsized_count=0
    )


@pytest.mark.parametrize(
    ("weeks_with_work", "is_known"), [(3, False), (4, True)], ids=["three", "four"]
)
def test_an_area_that_finished_work_in_too_few_weeks_has_no_known_pace(
    weeks_with_work: int, is_known: bool
):
    """
    Its goal is never said to fit.
    """
    stands = outlook(
        manifest_item("write", size="S"),
        works=("write",),
        observations=finished_in_weeks(
            dict.fromkeys(range(1, weeks_with_work + 1), 10)
        ),
    )

    assert stands.fits is (GoalFit.YES if is_known else None)
    assert [type(finding) for finding in stands.findings()] == (
        [] if is_known else [GoalPaceNotKnown]
    )


def test_the_weeks_since_the_last_look_say_nothing_of_the_pace():
    """
    A look of two weeks ago does not make the last weeks idle ones.
    """
    seen_before = replace(
        finished_in_weeks(dict.fromkeys(range(3, 11), 10)),
        made_at=NOW - timedelta(weeks=2),
    )
    stands = outlook(manifest_item("write"), works=("write",), observations=seen_before)

    assert stands.pace.measured_week.lowest == 10


def test_finished_work_counts_by_the_lines_it_changed():
    """
    What its plan estimated comes second, the middle size last.
    """
    weeks = finished_in_weeks({1: 3, 2: 1, 3: 1, 4: 1})
    by_lines, by_estimate, unsized, *others = weeks.works
    works = (
        replace(by_lines, size="S", changed_line_count=1000),
        replace(by_estimate, size="S", changed_line_count=None),
        replace(unsized, changed_line_count=None),
        *others,
    )
    stands = outlook(
        manifest_item("write", size="M"),
        works=("write",),
        observations=replace(weeks, works=works),
    )

    week = stands.pace.measured_week
    assert (week.highest, week.unsized_count) == (4 + 1 + 2, 1)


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
        observations=finished_in_weeks(every_week(2)),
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


@pytest.mark.parametrize(
    ("count", "finding"), [(8, GoalNoLongerFits), (6, GoalFitsPlannedPaceOnly)]
)
def test_a_goal_that_does_not_fit_says_how_much_does_at_both_paces(
    count: int, finding: type[GoalPaceFinding]
):
    """
    Two weeks at ten points and at the fifteen planned.
    """
    items = large_items(count)
    stands = outlook(
        *items.values(),
        works=tuple(items),
        observations=finished_in_weeks(every_week(10)),
    )

    assert list(stands.findings()) == [
        finding(
            title="defence",
            deadline=NEXT_FRIDAY,
            open_points=4 * count,
            points_due_earlier=0,
            measured_pace=WeeklyPace(middle=10, lowest=10, highest=10, unsized_count=0),
            points_that_fit=20,
            planned_pace=15,
            points_that_fit_as_planned=30,
        )
    ]


def test_a_goal_whose_open_work_waits_and_whose_pieces_are_missing_says_both():
    """
    One piece is open and no task, one was never seen, so it is not called fitting.
    """
    weeks = finished_in_weeks(every_week(10))
    stands = outlook(
        works=("check", "unheard-of"),
        observations=replace(seen("check"), works=(*seen("check").works, *weeks.works)),
    )

    assert stands.fits is None
    assert list(stands.findings()) == [
        GoalWaitsForOtherWork(title="defence"),
        GoalPiecesNotFound(title="defence", piece_count=1),
    ]


# %% the next step


def test_the_goal_due_first_gives_the_next_step_and_each_keeps_its_own_order():
    """
    Although the later goal has less time to spare; it names its second item first.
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
    ] == [item_reference(f"part-{number}") for number in (0, 5, 2, 3, 4, 1)]


def test_work_of_several_goals_belongs_to_the_one_due_first():
    """
    A goal that fits only as planned still leads one of a later year.
    """
    items = large_items(6)
    goals = review(
        *items.values(),
        goals=(
            goal("part-0", identifier="next year", deadline=date(2031, 2, 1)),
            goal(*items, identifier="near"),
        ),
        observations=finished_in_weeks(every_week(10)),
    )

    outlook = goals.outlook_by_work_name[
        WorkReferenceText().caseless_name_of(reference=item_reference("part-0"))
    ]
    assert (outlook.aim.title, outlook.fits) == ("near", GoalFit.TIGHT)


@pytest.mark.parametrize(
    ("pull_request", "is_step"),
    [(None, True), (open_pull_request(), False)],
    ids=["not begun", "in review already"],
)
def test_what_the_work_of_a_goal_waits_for_is_a_step_of_the_goal(
    pull_request: SeenPullRequest | None, is_step: bool
):
    """
    Also through other waiting work; work in review waits for nothing any more.
    """
    last, between = (
        ObservedWork(
            work=item_reference(waiting),
            waits_for=(item_reference(awaited),),
            pull_request=pull_request,
        )
        for waiting, awaited in (("write", "measure"), ("measure", "build"))
    )
    knowledge_of_goal = goal("write")
    (task,) = review(
        manifest_item("build"),
        goals=(knowledge_of_goal,),
        observations=Observations(made_at=NOW, works=(last, between)),
    ).tasks

    assert task.goals == ((knowledge_of_goal,) if is_step else ())
    assert (task.state is WorkState.AIMED) is is_step


def test_what_a_step_waits_for_comes_directly_before_it():
    """
    The goal names the waiting work second.
    """
    waiting = ObservedWork(
        work=item_reference("second"), waits_for=(item_reference("needed"),)
    )
    goals = review(
        *(manifest_item(name) for name in ("needed", "third", "first")),
        goals=(goal("first", "second", "third"),),
        observations=Observations(made_at=NOW, works=(waiting,)),
    )

    assert [
        task.work_reference for task in goals.next_steps_among(tasks=goals.tasks)
    ] == [item_reference(name) for name in ("first", "needed", "third")]
