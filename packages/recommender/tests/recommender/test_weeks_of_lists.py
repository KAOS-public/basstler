"""
Tests for four weeks of lists on end: whatever the owner does of them, the area behind
its least share comes first, and no list comes back day after day.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum

import pytest

from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.benefit_order import BenefitOrder
from basstler.recommender.day_plan import (
    DayPlan,
    DayPlanner,
    ListingReason,
    DayPlanEntry,
)
from basstler.recommender.goals import Goal, Goals
from basstler.recommender.observations import (
    ObservationCertainty,
    Observations,
    ObservedEnd,
    ObservedWork,
)
from basstler.recommender.private_inputs import (
    BenefitJudgements,
    BenefitSize,
    SetAsideReason,
    WorkDone,
    WorkLog,
)
from basstler.recommender.shown_days import ShownDay, ShownDays

from basstler_testing.manifest_builders import manifest_item

from .ranked_work_builders import (
    benefit,
    daily_list_policy,
    item_reference,
    open_tasks,
)

MONDAY = date(2030, 1, 21)
"""
The first day.
"""

DAY_COUNT = 28
"""
How many days the lists are made for.
"""

THESIS = "thesis"
"""
The area with half of the week as its least share.
"""

LEAST_THESIS_POINTS = 15
"""
That share of a week of thirty points.
"""


class Doing(StrEnum):
    """
    What the owner does of every list.
    """

    ALL = "all of it"
    FIRST = "its first entry"
    NONE = "nothing"

    def of(self, *, plan: DayPlan) -> tuple[DayPlanEntry, ...]:
        """
        :param plan: A day's list.
        :return: The entries done.
        """
        tasks = tuple(
            entry
            for entry in plan.entries
            if entry.listed_because is not ListingReason.FIND_OUT
        )
        return {Doing.ALL: tasks, Doing.FIRST: tasks[:1], Doing.NONE: ()}[self]


@dataclass(kw_only=True)
class Month:
    """
    Four weeks of lists, each knowing what was done of those before it.
    """

    doing: Doing
    """
    What the owner does of each.
    """

    items: tuple[dict, ...]
    """
    The work open at first.
    """

    knowledge: OwnerKnowledge
    """
    What is known of it by now.
    """

    plans: dict[date, DayPlan] = field(default_factory=dict)
    """
    The list of each day.
    """

    def live(self) -> None:
        """
        Make and work through the list of each day.
        """
        for days_later in range(DAY_COUNT):
            self._live_day(day=MONDAY + timedelta(days=days_later))

    def _live_day(self, *, day: date) -> None:
        """
        :param day: The day to make the list for and to work through.
        """
        order = BenefitOrder(day=day)
        plan = DayPlanner(
            policy=daily_list_policy(),
            knowledge=self.knowledge,
            benefit_order=order,
            orders=(order,),
        ).plan(tasks=open_tasks(*self.items))
        self.plans[day] = plan
        tasks = [entry.task for entry in self.doing.of(plan=plan)]
        done = {task.work_name for task in tasks}
        end = ObservedEnd(
            state=SetAsideReason.FINISHED,
            certainty=ObservationCertainty.CERTAIN,
            proof_text="It landed.",
            seen_at=day,
        )
        known = self.knowledge
        self.knowledge = replace(
            known,
            observations=replace(
                known.observations,
                made_at=datetime(day.year, day.month, day.day, 20, tzinfo=UTC),
                works=tuple(
                    replace(work, end=end) if work.work_name in done else work
                    for work in known.observations.works
                ),
            ),
            work_log=WorkLog(
                work_done=(
                    *known.work_log.work_done,
                    *(
                        WorkDone(
                            focus_area_name=area_name,
                            day=day,
                            points=points,
                            work=task.work_reference,
                        )
                        for task in tasks
                        for area_name, points in task.points_by_area.items()
                    ),
                )
            ),
            shown=known.shown.with_day(
                shown=ShownDay(
                    day=day,
                    works=tuple(entry.task.work_reference for entry in plan.entries),
                )
            ),
        )

    def thesis_points_until(self, *, day: date) -> float:
        """
        :param day: A day.
        :return: The points done for the thesis in its week before it.
        """
        monday = day - timedelta(days=day.weekday())
        return sum(
            work.points
            for work in self.knowledge.work_log.work_done
            if work.focus_area_name == THESIS and monday <= work.day < day
        )


def month_of(*, doing: Doing, begun_thesis_count: int) -> Month:
    """
    :param doing: What the owner does of each list.
    :param begun_thesis_count: How many of the sixty thesis pieces are begun.
    :return: The month of an owner whose tools and teaching are all begun, help more
        than the thesis, and hold a goal due within the month.
    """
    sizes = ("S", "M", "L")
    works = {
        f"{area}-{number}": (area, sizes[number % len(sizes)])
        for area, count in ((THESIS, 60), ("tooling", 40), ("teaching", 40))
        for number in range(count)
    }
    begun = {
        name
        for number, name in enumerate(works)
        if number < begun_thesis_count or works[name][0] != THESIS
    }
    month = Month(
        doing=doing,
        items=tuple(
            manifest_item(name, title=name, focus=area, size=size)
            for name, (area, size) in works.items()
        ),
        knowledge=OwnerKnowledge(
            benefits=BenefitJudgements(
                judgements=tuple(
                    benefit(
                        name,
                        size=BenefitSize.SOME if area == THESIS else BenefitSize.LOT,
                    )
                    for name, (area, _) in works.items()
                )
            ),
            goals=Goals(
                goals=(
                    Goal(
                        identifier="course",
                        title="The course",
                        focus_area_name="teaching",
                        works=tuple(
                            item_reference(f"teaching-{number}") for number in range(4)
                        ),
                        deadline=MONDAY + timedelta(days=16),
                    ),
                )
            ),
            observations=Observations(
                works=tuple(
                    ObservedWork(
                        work=item_reference(name),
                        is_started=name in begun,
                        started_on=(
                            MONDAY - timedelta(days=9) if name in begun else None
                        ),
                    )
                    for name in works
                )
            ),
        ),
    )
    month.live()
    return month


@pytest.mark.parametrize("begun_thesis_count", [60, 4])
def test_half_of_every_week_is_thesis_when_the_lists_are_done(begun_thesis_count: int):
    """
    Whether its work is begun or waits as ideas.
    """
    month = month_of(doing=Doing.ALL, begun_thesis_count=begun_thesis_count)

    points = Counter()
    for work in month.knowledge.work_log.work_done:
        if work.focus_area_name == THESIS:
            points[work.day.isocalendar().week] += work.points
    assert len(points) == DAY_COUNT / 7
    assert {
        week: done for week, done in points.items() if done < LEAST_THESIS_POINTS
    } == {}


@pytest.mark.parametrize("doing", Doing)
def test_the_thesis_comes_first_until_it_has_its_half_of_the_week(doing: Doing):
    """
    Although the other work helps more and one goal is near.
    """
    month = month_of(doing=doing, begun_thesis_count=60)

    assert {
        day: plan.entries[0].task.title
        for day, plan in month.plans.items()
        if month.thesis_points_until(day=day) < LEAST_THESIS_POINTS
        and plan.entries[0].task.focus_area_name != THESIS
    } == {}


def test_an_owner_who_does_nothing_sees_other_work_after_three_working_days():
    """
    No piece is on the lists of more than three working days within a week and a half.
    """
    month = month_of(doing=Doing.NONE, begun_thesis_count=60)

    days_of = {}
    for day, plan in month.plans.items():
        for entry in plan.entries:
            if day.weekday() < 5:
                days_of.setdefault(entry.task.title, []).append(day)
    assert {
        title: days
        for title, days in days_of.items()
        if any(
            later - earlier < timedelta(days=10)
            for earlier, later in zip(days, days[3:], strict=False)
        )
    } == {}
