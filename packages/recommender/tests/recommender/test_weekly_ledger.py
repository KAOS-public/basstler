"""
Tests for basstler.recommender.weekly_ledger: the shares of a planned week, and the area
the week needs served.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta

import pytest

from basstler.recommender.exceptions import WeekBelowPlan
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.private_inputs import WorkDone
from basstler.recommender.weekly_ledger import WeeklyLedger, WeeklyRhythm
from basstler.text_file import TextFile

from basstler_testing.constants.paths import PriorityPolicyFile

from .ranked_work_builders import daily_list_policy

WEDNESDAY = date(2030, 1, 23)
"""
The day every ledger here is about; its week starts on Monday the 21st.
"""


def done(area_name: str, *, points: int, days_ago: int = 0) -> WorkDone:
    """
    :param area_name: The focus area worked on.
    :param points: What was done for it.
    :param days_ago: How long before :data:`WEDNESDAY`.
    :return: The work.
    """
    return WorkDone(
        focus_area_name=area_name,
        day=WEDNESDAY - timedelta(days=days_ago),
        points=points,
    )


def ledger(*work_done: WorkDone, working_days_per_week: int = 5) -> WeeklyLedger:
    """
    :param work_done: The work done so far.
    :param working_days_per_week: How many days of a week the owner works.
    :return: The ledger on :data:`WEDNESDAY`, of weeks of thirty points by default.
    """
    return WeeklyLedger(
        policy=daily_list_policy(),
        day=WEDNESDAY,
        work_done=work_done,
        rhythm=WeeklyRhythm(working_days_per_week=working_days_per_week),
    )


# %% the most share


@pytest.mark.parametrize(
    ("done_points", "task_points", "has_room"),
    [(0, 4, True), (5, 4, True), (6, 4, False), (9, 0, False)],
)
def test_an_area_has_room_while_a_task_keeps_it_within_its_share_of_the_planned_week(
    done_points: int, task_points: int, has_room: bool
):
    """
    Tooling takes nine of the thirty planned points, even when nothing else was done.
    """
    week = ledger(done("tooling", points=done_points))

    assert week.has_room_for(area_name="tooling", points=task_points) is has_room


def test_shares_count_against_the_days_the_owner_plans_to_work():
    """
    Three working days make a week of eighteen points, of which tooling takes 5.4.
    """
    week = ledger(working_days_per_week=3)

    assert week.most_points_of(area_name="tooling") == 5.4


@pytest.mark.parametrize("area_name", ["thesis", "teaching", None])
def test_an_area_without_a_most_share_always_has_room(area_name: str | None):
    """
    One with only a least share, one without a target and work of no area.
    """
    week = ledger(done("thesis", points=30), done("teaching", points=30))

    assert week.has_room_for(area_name=area_name, points=4)


def test_a_new_week_gives_an_area_its_room_back():
    """
    Sunday's points belong to the week before.
    """
    week = ledger(done("tooling", points=9, days_ago=3))

    assert week.has_room_for(area_name="tooling", points=4)


def test_planned_work_takes_its_areas_room():
    """
    As if it were done already.
    """
    week = ledger(done("tooling", points=4)).with_planned(area_name="tooling", points=4)

    assert not week.has_room_for(area_name="tooling", points=2)


# %% the area to serve


@pytest.mark.parametrize(
    ("done_points", "area_name"),
    [
        ({}, "thesis"),
        ({"thesis": 13}, "tooling"),
        ({"thesis": 15, "tooling": 3}, None),
    ],
)
def test_the_area_missing_the_most_points_of_its_least_share_is_furthest_behind(
    done_points: dict[str, int], area_name: str | None
):
    """
    The thesis is due fifteen points and tooling three; the others are due none.
    """
    week = ledger(*(done(name, points=points) for name, points in done_points.items()))

    assert (
        week.area_furthest_behind(area_names=daily_list_policy().focus_area_names)
        == area_name
    )


def test_an_area_that_is_only_capped_is_never_behind():
    """
    It misses no points, and still takes no more than its nine.
    """
    week = replace(
        ledger(done("tooling", points=9)),
        policy=PriorityPolicy.from_yaml(
            text=TextFile(path=PriorityPolicyFile.ONLY_MOST_SHARE.value).read()
        ),
    )

    assert week.points_missing_for(area_name="tooling") == 0
    assert not week.has_room_for(area_name="tooling", points=1)


@pytest.mark.parametrize(
    ("days_ago", "area_name"), [(11, None), (12, "teaching"), (20, "teaching")]
)
def test_an_area_is_served_before_its_wait_runs_out(
    days_ago: int, area_name: str | None
):
    """
    The next list may be three days off, so on the twelfth of fourteen days it is due.
    """
    week = ledger(done("teaching", points=1, days_ago=days_ago))

    assert week.area_waiting_too_long(area_names=("teaching",)) == area_name


def test_an_area_never_served_waits_since_the_first_work_known():
    """
    Nothing says since when it waited otherwise.
    """
    week = ledger(
        done("teaching", points=1, days_ago=9), done("teaching", points=1, days_ago=1)
    )

    assert week.days_waited_by(area_name="household") == 9


def test_no_area_waits_while_no_work_is_known():
    """
    An empty work log says nothing about waits.
    """
    assert ledger().area_waiting_too_long(area_names=("teaching", "household")) is None


# %% a week that held less than planned


def test_a_week_below_its_plan_tells_the_real_shares():
    """
    Ten of thirty points: tooling took 40% of what was done.
    """
    shortfall = ledger(
        done("thesis", points=6, days_ago=8), done("tooling", points=4, days_ago=7)
    ).last_week_shortfall

    assert shortfall == WeekBelowPlan(
        monday=date(2030, 1, 14),
        points_by_area={"thesis": 6, "tooling": 4},
        planned_points=30,
    )
    assert "thesis 60%, tooling 40%" in shortfall.error_message()


@pytest.mark.parametrize(
    "work_done",
    [
        (),
        (done("thesis", points=30, days_ago=8),),
        (done("thesis", points=3),),
        (done("thesis", points=3, days_ago=WEDNESDAY.weekday()),),
    ],
    ids=("nothing known", "held as planned", "this week is not over", "this monday"),
)
def test_no_shortfall_is_told_without_a_finished_week_below_its_plan(
    work_done: tuple[WorkDone, ...],
):
    """
    A week without any known work was more likely not logged.
    """
    assert ledger(*work_done).last_week_shortfall is None
