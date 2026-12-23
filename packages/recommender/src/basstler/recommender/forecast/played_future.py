"""
Playing the rest of the work through many times, each day a copy of a past one.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from functools import cached_property

import numpy

from basstler.recommender.forecast.known_work import KnownWork
from basstler.recommender.forecast.pace import DailyChance, Pace, WorkHistory

WHOLE_PAST_DAY_COUNT = 10_000
"""
More days than any history has: a run remembering this many copies from all of it.
"""

# %% the days played


@dataclass(frozen=True, kw_only=True)
class FutureDays:
    """
    How the coming days go in each run: stretches of past days, copied.
    """

    past_day_indices: numpy.ndarray
    """
    For each run and coming day, which past day it copies.
    """

    @classmethod
    def draw(
        cls,
        *,
        random: numpy.random.Generator,
        past_day_count: int,
        run_count: int,
        day_count: int,
        stretch_day_count: int = 3,
        memory_day_counts: tuple[int, ...] = (14, 28, WHOLE_PAST_DAY_COUNT),
    ) -> FutureDays:
        """
        :param random: The source of chance.
        :param past_day_count: How many past days there are to copy.
        :param run_count: How many runs are played.
        :param day_count: How many coming days each run plays.
        :param stretch_day_count: How many days in a row are copied together.
        :param memory_day_counts: How far back a run may copy from; each run keeps to
            one of them, so that the runs disagree on how lasting the latest pace is.
        :return: The days of every run.
        """
        memory = numpy.minimum(
            random.choice(memory_day_counts, size=run_count), past_day_count
        )[:, None]
        stretch_count = -(-day_count // stretch_day_count)
        starts = (random.random((run_count, stretch_count)) * memory).astype(int)
        offsets = numpy.repeat(starts, stretch_day_count, axis=1) + numpy.tile(
            numpy.arange(stretch_day_count), stretch_count
        )
        return cls(
            past_day_indices=(past_day_count - memory + offsets % memory)[:, :day_count]
        )


# %% the runs


@dataclass(frozen=True, kw_only=True)
class PlayedFuture:
    """
    The rest of one day's known work, played through many times.

    A day is counted from the forecast day, which is 0; a step that does not land within
    the played days has the first day after them.
    """

    work: KnownWork
    """
    The work played.
    """

    merge_chance: DailyChance
    """
    The chance of a pull request to merge, by the days it has been open.
    """

    start_chance: DailyChance
    """
    The chance of an item to get a pull request, by the days it has been planned.
    """

    merge_busyness: numpy.ndarray
    """
    For each run and day, how many times busier than ordinary merging is.
    """

    start_busyness: numpy.ndarray
    """
    For each run and day, how many times busier than ordinary starting items is.
    """

    merged_counts: numpy.ndarray
    """
    For each run and day, how many pull requests merge in the whole repository.
    """

    start_luck: numpy.ndarray
    """
    For each step and run, how much chance adds up before it is started.
    """

    merge_luck: numpy.ndarray
    """
    For each step and run, how much chance adds up before it merges.
    """

    @classmethod
    def play(
        cls,
        *,
        history: WorkHistory,
        day: date,
        day_count: int,
        run_count: int = 1000,
        seed: int = 0,
    ) -> PlayedFuture:
        """
        :param history: The work on every past day.
        :param day: The day forecast from, which nothing later is read for.
        :param day_count: How many days are played.
        :param run_count: How many times they are played.
        :param seed: What the runs' chance is drawn from; the same seed plays the same
            runs.
        :raises HistoryTooShort: If too few days lie before the day.
        :return: The runs.
        """
        pace: Pace = history.pace_on(day=day)
        work = history.work_on(day=day)
        random = numpy.random.default_rng(seed)
        copied = FutureDays.draw(
            random=random,
            past_day_count=len(pace.merged_counts),
            run_count=run_count,
            day_count=day_count,
        ).past_day_indices
        return cls(
            work=work,
            merge_chance=pace.merge_chance,
            start_chance=pace.start_chance,
            merge_busyness=pace.merge_busyness[copied],
            start_busyness=pace.start_busyness[copied],
            merged_counts=pace.merged_counts[copied],
            start_luck=random.exponential(size=(len(work.steps), run_count)),
            merge_luck=random.exponential(size=(len(work.steps), run_count)),
        )

    @property
    def run_count(self) -> int:
        """
        How many times the work is played.
        """
        return self.merge_busyness.shape[0]

    @property
    def day_count(self) -> int:
        """
        How many days are played.
        """
        return self.merge_busyness.shape[1]

    @cached_property
    def opening_days(self) -> numpy.ndarray:
        """
        For each step and run, the day its pull request is opened, below 0 for one
        already open.
        """
        opening_days = numpy.empty((len(self.work.steps), self.run_count), dtype=int)
        for position, step in enumerate(self.work.steps):
            if step.is_opened:
                opening_days[position] = (
                    step.pull_request.opened_on - self.work.day
                ).days
                continue
            if step.is_held:
                opening_days[position] = self.day_count
                continue
            opening_days[position] = self._first_day_reaching(
                rates=self.start_chance.rates_after(
                    days=numpy.arange(self.day_count)
                    + (self.work.day - step.known_since).days
                )
                * self.start_busyness,
                released=self._latest(
                    days=opening_days, positions=self.work.waits_on[position]
                ),
                luck=self.start_luck[position],
            )
        return opening_days

    @cached_property
    def landing_days(self) -> numpy.ndarray:
        """
        For each step and run, the day it lands.
        """
        landing_days = numpy.empty((len(self.work.steps), self.run_count), dtype=int)
        for position in range(len(self.work.steps)):
            landing_days[position] = self._landing_days_of(
                position=position, landing_days=landing_days
            )
        return landing_days

    def landing_days_with(
        self, *, landed: frozenset[int]
    ) -> Mapping[int, numpy.ndarray]:
        """
        :param landed: The positions of steps that land at once.
        :return: For each step waiting on one of them, the day it then lands in each run,
            by its position; every other step is unmoved.
        """
        landing_days = self.landing_days.copy()
        landing_days[list(landed)] = 0
        waiting = sorted(
            {
                dependent
                for position in landed
                for dependent in self.work.waited_on_by[position]
            }
            - landed
        )
        for position in waiting:
            landing_days[position] = self._landing_days_of(
                position=position, landing_days=landing_days
            )
        return {position: landing_days[position] for position in waiting}

    def _landing_days_of(
        self, *, position: int, landing_days: numpy.ndarray
    ) -> numpy.ndarray:
        """
        :param position: A step.
        :param landing_days: The days every step before it lands.
        :return: The day it lands in each run.
        """
        if self.work.steps[position].is_held:
            return numpy.full(self.run_count, self.day_count)
        opened = self.opening_days[position]
        released = numpy.maximum(
            opened,
            self._latest(days=landing_days, positions=self.work.waits_on[position]),
        )
        ages = numpy.maximum(numpy.arange(self.day_count) - opened[:, None], 0)
        return self._first_day_reaching(
            rates=self.merge_chance.rates_after(days=ages) * self.merge_busyness,
            released=released,
            luck=self.merge_luck[position],
        )

    def _latest(
        self, *, days: numpy.ndarray, positions: tuple[int, ...]
    ) -> numpy.ndarray:
        """
        :return: For each run, the latest day among the steps, 0 at the earliest.
        """
        return numpy.maximum(
            days[list(positions)].max(axis=0, initial=0),
            0,
        )

    def _first_day_reaching(
        self, *, rates: numpy.ndarray, released: numpy.ndarray, luck: numpy.ndarray
    ) -> numpy.ndarray:
        """
        :param rates: The chance of each run and day.
        :param released: The first day of each run whose chance counts.
        :param luck: How much chance has to add up in each run.
        :return: The day it does in each run, the first unplayed day when it never does.
        """
        counts = numpy.arange(self.day_count) >= released[:, None]
        reached = numpy.cumsum(rates * counts, axis=1) >= luck[:, None]
        return numpy.where(reached.any(axis=1), reached.argmax(axis=1), self.day_count)
