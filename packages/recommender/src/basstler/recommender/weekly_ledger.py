"""
The points each focus area took of a week and of the policy's shares of it, which decide
the area a day's next work comes from.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date, timedelta

from basstler.recommender.exceptions import LeastShareMissedLastWeek, WeekBelowPlan
from basstler.recommender.priority_policy import PriorityPolicy, WeeklyTarget
from basstler.recommender.private_inputs import WorkDone
from basstler.recommender.work_task import WorkActivity

# %% the owner's weeks


@dataclass(frozen=True, kw_only=True)
class WeeklyRhythm:
    """
    How the owner's weeks run.
    """

    working_days_per_week: int = 5
    """
    How many days of a week the owner works, each worth the policy's budget of a day.
    """

    longest_wait_days: int = 14
    """
    The most days an area with work known to be useful goes without any.
    """

    most_days_between_lists: int = 3
    """
    The longest time from one list to the next, a weekend by default: an area whose wait
    would run out in between is served early.
    """

    most_working_days_without_log: int = 3
    """
    How many working days, the one planned included, may pass since the last work logged
    before the log counts as outdated.
    """

    def is_working_day(self, *, day: date) -> bool:
        """
        :param day: A day.
        :return: Whether the owner works on it.
        """
        return day.weekday() < self.working_days_per_week

    def count_working_days(self, *, after: date, until: date) -> int:
        """
        :param after: A day.
        :param until: A later one.
        :return: How many days the owner works after the first, up to the second.
        """
        return sum(
            self.is_working_day(day=after + timedelta(days=days_later))
            for days_later in range(1, (until - after).days + 1)
        )


# %% the ledger


@dataclass(frozen=True, kw_only=True)
class WeeklyLedger:
    """
    The work done and planned up to one day, held against the policy's weekly targets.

    A week starts on Monday.
    """

    policy: PriorityPolicy
    """
    The policy whose targets the areas are held to.
    """

    day: date
    """
    The day being planned.
    """

    work_done: tuple[WorkDone, ...]
    """
    The work done so far and what is already planned for :attr:`day`.
    """

    rhythm: WeeklyRhythm
    """
    How the owner's weeks run.
    """

    @property
    def planned_points_of_the_week(self) -> int:
        """
        The points a whole week is planned to hold, which every share is a share of,
        however much of them is done.
        """
        return (
            self.policy.daily_queue.maximum_point_budget_for_the_day
            * self.rhythm.working_days_per_week
        )

    def target_of(self, *, area_name: str | None) -> WeeklyTarget | None:
        """
        :param area_name: A focus area, ``None`` for work serving none.
        :return: The policy's target for it, ``None`` when it sets none.
        """
        return next(
            (
                target
                for target in self.policy.weekly_targets
                if target.focus_area_name == area_name
            ),
            None,
        )

    def points_of(self, *, area_name: str) -> int:
        """
        :param area_name: A focus area.
        :return: The points it took so far of the week holding :attr:`day`.
        """
        return self.points_by_area(first_day=self.monday, last_day=self.day)[area_name]

    @property
    def last_day_with_work(self) -> date | None:
        """
        The last day up to :attr:`day` that work is known of, ``None`` without any.
        """
        return max(
            (work.day for work in self.work_done if work.day <= self.day), default=None
        )

    @property
    def monday(self) -> date:
        """
        The first day of the week holding :attr:`day`.
        """
        return self.day - timedelta(days=self.day.weekday())

    def points_by_area(self, *, first_day: date, last_day: date) -> Counter[str]:
        """
        :param first_day: The first day counted.
        :param last_day: The last day counted.
        :return: The points each area took on those days.
        """
        points = Counter()
        for work in self.work_done:
            if first_day <= work.day <= last_day:
                points[work.focus_area_name] += work.points
        return points

    @property
    def last_monday(self) -> date:
        """
        The first day of the week before.
        """
        return self.monday - timedelta(weeks=1)

    @property
    def points_of_last_week(self) -> Counter[str]:
        """
        The points each area took in the week before.
        """
        return self.points_by_area(
            first_day=self.last_monday, last_day=self.monday - timedelta(days=1)
        )

    @property
    def least_shares_missed_last_week(self) -> tuple[LeastShareMissedLastWeek, ...]:
        """
        Each area that ended the week before below its least share, none when no work of
        that week is known.
        """
        points = self.points_of_last_week
        if points.total() == 0:
            return ()
        return tuple(
            LeastShareMissedLastWeek(
                monday=self.last_monday,
                focus_area_name=target.focus_area_name,
                done_points=points[target.focus_area_name],
                least_points=least_points,
            )
            for target in self.policy.weekly_targets
            if points[target.focus_area_name]
            < (least_points := self.least_points_of(area_name=target.focus_area_name))
        )

    @property
    def last_week_shortfall(self) -> WeekBelowPlan | None:
        """
        What the week before really held when less than planned was done in it, ``None``
        when it held as much or no work of it is known.
        """
        points = self.points_of_last_week
        if not 0 < points.total() < self.planned_points_of_the_week:
            return None
        return WeekBelowPlan(
            monday=self.last_monday,
            points_by_area=dict(points),
            planned_points=self.planned_points_of_the_week,
        )

    # %% the most share

    def most_points_of(self, *, area_name: str | None) -> float | None:
        """
        :param area_name: A focus area, ``None`` for work serving none.
        :return: The most points of a week it takes, ``None`` when it is not capped.
        """
        target = self.target_of(area_name=area_name)
        if target is None or target.most_point_share_of_the_week is None:
            return None
        return round(
            target.most_point_share_of_the_week * self.planned_points_of_the_week, 6
        )

    def has_room_for(self, *, area_name: str | None, points: float) -> bool:
        """
        :param area_name: A focus area, ``None`` for work serving none.
        :param points: What a task of the area counts.
        :return: Whether the area is below its most share and stays within it with the
            task.
        """
        most_points = self.most_points_of(area_name=area_name)
        if most_points is None:
            return True
        taken_points = self.points_of(area_name=area_name)
        return taken_points < most_points and taken_points + points <= most_points

    # %% the area to serve

    def area_waiting_too_long(self, *, area_names: Iterable[str]) -> str | None:
        """
        :param area_names: The areas with useful work.
        :return: The one that waited longest of those whose wait would run out before
            the next list, ``None`` when none would.
        """
        waits = {
            name: wait
            for name in area_names
            if (wait := self.days_waited_by(area_name=name)) is not None
            and wait + self.rhythm.most_days_between_lists
            > self.rhythm.longest_wait_days
        }
        return max(waits, key=lambda name: waits[name], default=None)

    def days_waited_by(self, *, area_name: str) -> int | None:
        """
        :param area_name: A focus area.
        :return: The days since any work was done for it, or since the first work known
            when none was; ``None`` when no work is known at all.
        """
        if self.last_day_with_work is None:
            return None
        known_days = [work.day for work in self.work_done if work.day <= self.day]
        days_of_area = [
            work.day
            for work in self.work_done
            if work.focus_area_name == area_name and work.day <= self.day
        ]
        return (self.day - max(days_of_area, default=min(known_days))).days

    def area_furthest_behind(self, *, area_names: Iterable[str]) -> str | None:
        """
        :param area_names: The areas with useful work.
        :return: The one missing the most points of its least share of the week,
            ``None`` when none misses any.
        """
        missing_points = {
            name: missing
            for name in area_names
            if (missing := self.points_missing_for(area_name=name)) > 0
        }
        return max(missing_points, key=lambda name: missing_points[name], default=None)

    def points_missing_for(self, *, area_name: str) -> float:
        """
        :param area_name: A focus area.
        :return: The points it still has to take this week to reach its least share, 0
            or below once it did or when it has none.
        """
        least_points = self.least_points_of(area_name=area_name)
        if least_points == 0:
            return 0
        return round(least_points - self.points_of(area_name=area_name), 6)

    def least_points_of(self, *, area_name: str | None) -> float:
        """
        :param area_name: A focus area, ``None`` for work serving none.
        :return: The points of a week its least share is, 0 when it has none.
        """
        target = self.target_of(area_name=area_name)
        if target is None or target.least_point_share_of_the_week is None:
            return 0
        return round(
            target.least_point_share_of_the_week * self.planned_points_of_the_week, 6
        )

    def points_needed_a_day_for(self, *, area_name: str) -> float:
        """
        :param area_name: A focus area.
        :return: The points it has to take on :attr:`day`, and on each working day after
            it, to reach its least share; at most what the policy gives a day.
        """
        taken_today = self.points_by_area(first_day=self.day, last_day=self.day)
        missing_points = (
            self.points_missing_for(area_name=area_name) + taken_today[area_name]
        )
        working_days_left = max(
            1, self.rhythm.working_days_per_week - self.day.weekday()
        )
        return min(
            missing_points / working_days_left,
            self.policy.daily_queue.maximum_point_budget_for_the_day,
        )

    def has_enough_today(self, *, area_name: str) -> bool:
        """
        :param area_name: A focus area.
        :return: Whether it took as much on :attr:`day` as it needs a day.
        """
        taken_today = self.points_by_area(first_day=self.day, last_day=self.day)
        return taken_today[area_name] >= self.points_needed_a_day_for(
            area_name=area_name
        )

    def points_planned_a_day_for(self, *, area_name: str | None) -> float:
        """
        :param area_name: A focus area, ``None`` for work serving none.
        :return: The points a working day the week plans for it: its least share, else
            its most share, else what the other areas' least shares leave, all when that
            is nothing.
        """
        week_points = (
            self.least_points_of(area_name=area_name)
            or self.most_points_of(area_name=area_name)
            or self.planned_points_of_the_week
            - sum(
                self.least_points_of(area_name=target.focus_area_name)
                for target in self.policy.weekly_targets
            )
            or self.planned_points_of_the_week
        )
        return week_points / self.rhythm.working_days_per_week

    # %% planning

    def with_planned(
        self,
        *,
        area_name: str | None,
        points: float,
        activity: WorkActivity | None = None,
    ) -> WeeklyLedger:
        """
        :param area_name: The area of a task planned for :attr:`day`, ``None`` when it
            serves none.
        :param points: What the task counts.
        :param activity: What the owner does, ``None`` when nothing says.
        :return: The ledger holding it too; work serving no area takes no share.
        """
        if area_name is None:
            return self
        planned = WorkDone(
            focus_area_name=area_name, day=self.day, points=points, activity=activity
        )
        return replace(self, work_done=(*self.work_done, planned))

    @property
    def work_of_the_week(self) -> tuple[WorkDone, ...]:
        """
        The work done and planned from :attr:`monday` to :attr:`day`.
        """
        return tuple(
            work for work in self.work_done if self.monday <= work.day <= self.day
        )
