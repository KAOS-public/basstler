"""
Whether earlier forecasts came true: what decides if a new one is worth printing.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta

from basstler.recommender.forecast.completion import CompletionForecast, RunShare
from basstler.recommender.forecast.known_work import WorkStep
from basstler.recommender.forecast.pace import ONE_DAY, WorkHistory
from basstler.recommender.forecast.played_future import PlayedFuture

# %% one earlier forecast


@dataclass(frozen=True, kw_only=True)
class DoneByStatement:
    """
    What a forecast said of some work: done by a day in 9 of 10 runs.
    """

    made_on: date
    """
    The day it was made.
    """

    done_by: date
    """
    The day named.
    """

    steps: tuple[WorkStep, ...]
    """
    The work, as it was known when the statement was made.
    """

    def came_true_in(self, *, history: WorkHistory) -> bool:
        """
        :param history: A history that knows the day named.
        :return: Whether every step had landed, or had been taken out of the plans, by
            the end of that day.
        """
        after = history.work_on(day=self.done_by + ONE_DAY)
        return all(after.has_settled(step=step) for step in self.steps)


# %% every earlier forecast


@dataclass(frozen=True, kw_only=True)
class TrackRecord:
    """
    How often earlier forecasts whose day has passed came true.
    """

    true_count: int
    """
    How many did.
    """

    decided_count: int
    """
    How many days have passed.
    """

    fewest_decided_count: int = 10
    """
    The fewest passed forecasts an honest record is judged on.
    """

    lowest_honest_share: float = 0.8
    """
    The lowest share that may come true of forecasts that claim 9 of 10.
    """

    @classmethod
    def before(
        cls, *, day: date, statements: Iterable[DoneByStatement], history: WorkHistory
    ) -> TrackRecord:
        """
        :param day: The day looked at from.
        :param statements: Earlier forecasts; one whose day has not passed is left out.
        :param history: The history they are compared with.
        :return: How they did.
        """
        outcomes = [
            statement.came_true_in(history=history)
            for statement in statements
            if statement.done_by < day
        ]
        return cls(true_count=sum(outcomes), decided_count=len(outcomes))

    @property
    def has_enough_decided(self) -> bool:
        """
        Whether enough days have passed to judge by.
        """
        return self.decided_count >= self.fewest_decided_count

    @property
    def is_honest(self) -> bool:
        """
        Whether forecasts may be printed: enough days have passed, and enough of them
        came true.
        """
        return (
            self.has_enough_decided
            and self.true_count / self.decided_count >= self.lowest_honest_share
        )


@dataclass(frozen=True, kw_only=True)
class Forecaster:
    """
    Forecasts one repository's plans from any past day, or from today.
    """

    history: WorkHistory
    """
    The work on every past day.
    """

    day_count: int = 60
    """
    How many days are played; what lands later has no date.
    """

    run_count: int = 1000
    """
    How many times they are played.
    """

    replayed_day_count: int = 28
    """
    How far back earlier forecasts are replayed from.
    """

    days_between_replays: int = 2
    """
    How many days apart the replayed forecasts are.
    """

    def future_from(self, *, day: date) -> PlayedFuture:
        """
        :param day: The day to forecast from.
        :raises HistoryTooShort: If too few days lie before it.
        :return: The rest of the work known then, played through.
        """
        return PlayedFuture.play(
            history=self.history,
            day=day,
            day_count=self.day_count,
            run_count=self.run_count,
        )

    @staticmethod
    def statements_of(
        *, future: PlayedFuture, groups: Iterable[tuple[int, ...]]
    ) -> tuple[DoneByStatement, ...]:
        """
        :param future: The runs to read.
        :param groups: The positions of the steps each statement is on.
        :return: By when each group is done, one that has no such day left out.
        """
        forecasts = [
            CompletionForecast(future=future, positions=positions)
            for positions in groups
        ]
        return tuple(
            DoneByStatement(
                made_on=future.work.day, done_by=done_by, steps=forecast.steps
            )
            for forecast in forecasts
            if (done_by := forecast.done_by(share=RunShare.NINE_OF_TEN)) is not None
        )

    def statements_on_steps(self, *, day: date) -> tuple[DoneByStatement, ...]:
        """
        :param day: The day to forecast from.
        :raises HistoryTooShort: If too few days lie before it.
        :return: What the forecast says of each single step it can name a day for.
        """
        future = self.future_from(day=day)
        return self.statements_of(
            future=future,
            groups=((position,) for position in range(len(future.work.steps))),
        )

    def track_record_on(self, *, day: date) -> TrackRecord:
        """
        :param day: The day looked at from.
        :return: How the forecasts of single steps in the weeks before it did, each
            replayed with what was known on its own day.
        """
        fewest = self.history.fewest_day_count
        replayed = [
            replayed_day
            for days_ago in range(
                1, self.replayed_day_count + 1, self.days_between_replays
            )
            if len(
                self.history.past_days_before(
                    day=(replayed_day := day - timedelta(days=days_ago))
                )
            )
            >= fewest
        ]
        return TrackRecord.before(
            day=day,
            statements=[
                statement
                for replayed_day in replayed
                for statement in self.statements_on_steps(day=replayed_day)
            ],
            history=self.history,
        )
