"""
By when chosen steps are done, read off a played future.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum
from functools import cached_property

import numpy

from basstler.recommender.forecast.exceptions import NothingLeftToForecast
from basstler.recommender.forecast.known_work import WorkStep
from basstler.recommender.forecast.played_future import PlayedFuture

# %% how sure


class RunShare(float, Enum):
    """
    In how many of the runs a statement has to hold.
    """

    HALF = 0.5
    """
    As likely as not.
    """

    NINE_OF_TEN = 0.9
    """
    Safe to promise, as long as past forecasts were honest.
    """


# %% when the steps are done


@dataclass(frozen=True, kw_only=True)
class DecidingChain:
    """
    The steps that most often finish last, each waiting on the one before it.
    """

    steps: tuple[WorkStep, ...]
    """
    The steps, the first to land first.
    """

    run_share: float
    """
    In which share of the runs the last of them is the last step to land.
    """


@dataclass(frozen=True, kw_only=True)
class CompletionForecast:
    """
    When the last of the chosen steps lands, in each run of a played future.
    """

    future: PlayedFuture
    """
    The runs.
    """

    positions: tuple[int, ...]
    """
    Where the chosen steps stand in the future's work, at least one.
    """

    @classmethod
    def of_named_work(
        cls, *, future: PlayedFuture, names: tuple[str, ...]
    ) -> CompletionForecast:
        """
        :param future: The runs.
        :param names: Plans and items, as ``<plan-id>`` or ``<plan-id>/<item-id>``.
        :raises NothingLeftToForecast: If none of them holds open work.
        :return: When all of their open steps are done.
        """
        positions_by_name = future.work.positions_by_plan | {
            item.text: (position,)
            for item, position in future.work.positions_by_item.items()
        }
        positions = {
            position for name in names for position in positions_by_name.get(name, ())
        }
        if not positions:
            raise NothingLeftToForecast(names=names)
        return cls(future=future, positions=tuple(sorted(positions)))

    @property
    def steps(self) -> tuple[WorkStep, ...]:
        """
        The chosen steps.
        """
        return tuple(self.future.work.steps[position] for position in self.positions)

    @cached_property
    def last_landing_days(self) -> numpy.ndarray:
        """
        For each run, the day the last step lands.
        """
        return self.future.landing_days[list(self.positions)].max(axis=0)

    def done_by(self, *, share: RunShare) -> date | None:
        """
        :param share: In how many of the runs the steps have to be done.
        :return: The first day by whose end they are, ``None`` when that lies beyond the
            played days.
        """
        days_needed = numpy.sort(self.last_landing_days)[
            int(numpy.ceil(share * self.future.run_count)) - 1
        ]
        if days_needed >= self.future.day_count:
            return None
        return self.future.work.day + timedelta(days=int(days_needed))

    def share_done_by(self, *, day: date) -> float:
        """
        :param day: A day to be done by.
        :return: The share of the runs in which the steps are done by its end.
        """
        return float(
            (
                self.last_landing_days
                <= min((day - self.future.work.day).days, self.future.day_count - 1)
            ).mean()
        )

    def landed_counts_within(self, *, days: int) -> numpy.ndarray:
        """
        :param days: A number of days.
        :return: For each run, how many of the steps land within them.
        """
        return (self.future.landing_days[list(self.positions)] < days).sum(axis=0)

    @cached_property
    def deciding_chain(self) -> DecidingChain:
        """
        The step that most often lands last, after what it waits on longest.
        """
        landing_days = self.future.landing_days
        last_positions = numpy.array(self.positions)[
            landing_days[list(self.positions)].argmax(axis=0)
        ]
        position, count = Counter(last_positions.tolist()).most_common(1)[0]
        runs = last_positions == position
        chain = [position]
        while needed := self.future.work.waits_on[chain[-1]]:
            chain.append(
                max(needed, key=lambda other: landing_days[other][runs].mean())
            )
        return DecidingChain(
            steps=tuple(self.future.work.steps[found] for found in reversed(chain)),
            run_share=count / self.future.run_count,
        )
