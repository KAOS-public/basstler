"""
How fast work moved on past days: how likely a step was to be started or merged, and how
busy each day was.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy

from basstler.plan.dependencies import ItemReference
from basstler.recommender.forecast.exceptions import HistoryTooShort
from basstler.recommender.forecast.known_work import (
    KnownWork,
    KnownWorkBuilder,
)
from basstler.recommender.forecast.plan_history import PlanHistory
from basstler.recommender.forecast.pull_request_history import PullRequestHistory

ONE_DAY = timedelta(days=1)
"""
The step the past is read and the future is played in.
"""

# %% chances


@dataclass(frozen=True, kw_only=True)
class DailyChance:
    """
    How likely something is to happen to a step on an ordinary day, by how many days ago
    something else did.
    """

    first_days: tuple[int, ...]
    """
    The fewest days of each group, ascending from 0.
    """

    rates: numpy.ndarray
    """
    Each group's events per step and day.
    """

    @classmethod
    def from_counts(
        cls,
        *,
        first_days: tuple[int, ...],
        events: Counter[int],
        waiting: Counter[int],
        average_weight: float = 5.0,
    ) -> DailyChance:
        """
        :param first_days: The fewest days of each group.
        :param events: How many steps it happened to, by their number of days.
        :param waiting: How many steps it could have happened to, a step counted once
            for every day, by their number of days.
        :param average_weight: How many steps' worth the average of all groups counts in
            each group.
        :return: The chances; a group seen on few days leans on the average of all.
        """
        event_totals = cls._totals(first_days=first_days, counts=events)
        waiting_totals = cls._totals(first_days=first_days, counts=waiting)
        average = event_totals.sum() / max(waiting_totals.sum(), 1)
        return cls(
            first_days=first_days,
            rates=(event_totals + average_weight * average)
            / (waiting_totals + average_weight),
        )

    @staticmethod
    def _totals(*, first_days: tuple[int, ...], counts: Counter[int]) -> numpy.ndarray:
        """
        :return: The counts added up per group.
        """
        totals = numpy.zeros(len(first_days))
        for days, count in counts.items():
            totals[numpy.searchsorted(first_days, days, side="right") - 1] += count
        return totals

    def rates_after(self, *, days: numpy.ndarray) -> numpy.ndarray:
        """
        :param days: Numbers of days, none negative.
        :return: The rate of the group each falls in.
        """
        return self.rates[numpy.searchsorted(self.first_days, days, side="right") - 1]


# %% one past day


@dataclass(frozen=True, kw_only=True)
class PastDay:
    """
    What one past day moved, and what it could have moved.
    """

    opened_count: int
    """
    How many pull requests were opened.
    """

    merged_count: int
    """
    How many pull requests merged.
    """

    merged_after: Counter[int]
    """
    The merged pull requests, by how many days they had been open.
    """

    mergeable_after: Counter[int]
    """
    Every pull request that waited on no other, by how many days it had been open.
    """

    started_after: Counter[int]
    """
    The plan items a pull request was opened for, by how many days they had been
    planned.
    """

    startable_after: Counter[int]
    """
    Every item that could have been started, by the same number of days.
    """


# %% the pace


@dataclass(frozen=True, kw_only=True)
class Pace:
    """
    The chances of steps on an ordinary day, and how busy each past day was.
    """

    merge_chance: DailyChance
    """
    The chance of a pull request to merge, by the days it has been open.
    """

    start_chance: DailyChance
    """
    The chance of an item to get a pull request, by the days it has been planned.
    """

    merged_counts: numpy.ndarray
    """
    How many pull requests merged on each past day, the latest last.
    """

    merge_busyness: numpy.ndarray
    """
    How many times more pull requests merged on each past day than on an ordinary one.
    """

    start_busyness: numpy.ndarray
    """
    How many times more items were started on each past day than on an ordinary one.
    """


@dataclass(kw_only=True)
class WorkHistory:
    """
    One repository's plans and pull requests on every past day.
    """

    plan_history: PlanHistory
    """
    The plans on each past day.
    """

    pull_requests: PullRequestHistory
    """
    Every pull request, with everything that happened to it so far.
    """

    chance_day_count: int = 28
    """
    Over how many of the latest days the chances of a step are counted.
    """

    first_days_of_groups: tuple[int, ...] = (0, 1, 3, 8)
    """
    The fewest days a step has waited in each group that shares a chance.
    """

    fewest_day_count: int = 14
    """
    The fewest past days a pace is read from.
    """

    stock_day_count: int = 7
    """
    Over how many of the latest days what is waiting now is averaged.
    """

    work_by_day: dict[date, KnownWork] = field(default_factory=dict)
    """
    The work known on each day asked for so far.
    """

    def work_on(self, *, day: date) -> KnownWork:
        """
        :param day: A day the plans were read for.
        :return: The work known at that day's first moment.
        """
        if day not in self.work_by_day:
            self.work_by_day[day] = KnownWorkBuilder(
                day=day,
                plan_history=self.plan_history,
                pull_requests=self.pull_requests.as_known_on(day=day),
            ).build()
        return self.work_by_day[day]

    def past_days_before(self, *, day: date) -> list[date]:
        """
        :param day: The day looked at from.
        :return: The days whose beginning and end are both known by then, latest last.
        """
        return [
            past
            for past in sorted(self.plan_history.days)
            if past + ONE_DAY <= day and past + ONE_DAY in self.plan_history.days
        ]

    def pace_on(self, *, day: date) -> Pace:
        """
        :param day: The day looked at from, which nothing later is read for.
        :raises HistoryTooShort: If fewer than :attr:`fewest_day_count` days lie before.
        :return: The pace of the days before it.
        """
        days = self.past_days_before(day=day)
        if len(days) < self.fewest_day_count:
            raise HistoryTooShort(
                known_day_count=len(days), needed_day_count=self.fewest_day_count
            )
        numbers_by_item = self.plan_history.pull_request_numbers_by_item(before=day)
        moved = [
            self.moved_on(past=past, numbers_by_item=numbers_by_item) for past in days
        ]
        recent = moved[-self.chance_day_count :]
        merge_chance = DailyChance.from_counts(
            first_days=self.first_days_of_groups,
            events=self._summed(past_day.merged_after for past_day in recent),
            waiting=self._summed(past_day.mergeable_after for past_day in recent),
        )
        start_chance = DailyChance.from_counts(
            first_days=self.first_days_of_groups,
            events=self._summed(past_day.started_after for past_day in recent),
            waiting=self._summed(past_day.startable_after for past_day in recent),
        )
        return Pace(
            merge_chance=merge_chance,
            start_chance=start_chance,
            merged_counts=numpy.array([past_day.merged_count for past_day in moved]),
            merge_busyness=self._busyness(
                chance=merge_chance,
                events=[past_day.merged_after for past_day in moved],
                waiting=[past_day.mergeable_after for past_day in moved],
            ),
            start_busyness=self._busyness(
                chance=start_chance,
                events=[past_day.started_after for past_day in moved],
                waiting=[past_day.startable_after for past_day in moved],
            ),
        )

    def moved_on(
        self, *, past: date, numbers_by_item: dict[ItemReference, int]
    ) -> PastDay:
        """
        :param past: A day whose beginning and end are known.
        :param numbers_by_item: The pull request of each item.
        :return: What moved on it, and what could have.
        """
        merged = Counter(
            (past - known.opened_on) // ONE_DAY
            for known in self.pull_requests.pull_requests
            if known.merged_on == past
        )
        started = Counter(
            (past - step.known_since) // ONE_DAY
            for step in self.work_on(day=past).steps
            if not step.is_opened
            and any(
                item in numbers_by_item
                and numbers_by_item[item] in self.pull_requests.by_number
                and self.pull_requests.by_number[numbers_by_item[item]].opened_on
                == past
                for item in step.items
            )
        )
        after = self.work_on(day=past + ONE_DAY)
        mergeable: Counter[int] = Counter(merged)
        startable: Counter[int] = Counter(started)
        for step, needed in zip(after.steps, after.waits_on, strict=True):
            if step.is_held:
                continue
            if step.is_opened and not needed:
                mergeable[(past - step.pull_request.opened_on) // ONE_DAY] += 1
            if not step.is_opened and all(
                after.steps[position].is_opened for position in needed
            ):
                startable[(past - step.known_since) // ONE_DAY] += 1
        return PastDay(
            opened_count=sum(
                known.opened_on == past for known in self.pull_requests.pull_requests
            ),
            merged_count=merged.total(),
            merged_after=merged,
            mergeable_after=mergeable,
            started_after=started,
            startable_after=startable,
        )

    @staticmethod
    def _summed(counters: Iterable[Counter[int]]) -> Counter[int]:
        """
        :return: The counts of every counter together.
        """
        return sum(counters, Counter())

    def _busyness(
        self,
        *,
        chance: DailyChance,
        events: list[Counter[int]],
        waiting: list[Counter[int]],
    ) -> numpy.ndarray:
        """
        :param chance: The chance of the events.
        :param events: What happened on each past day, latest last.
        :param waiting: What could have happened on each.
        :return: Each day's number of events, over the number the chances expect of
            what could happen now: a day does not move more because more is waiting.
        """
        expected = sum(
            count * chance.rates_after(days=numpy.array(days))
            for days, count in self._summed(waiting[-self.stock_day_count :]).items()
        )
        if not expected:
            return numpy.zeros(len(events))
        return numpy.array(
            [day.total() * self.stock_day_count / expected for day in events]
        )
