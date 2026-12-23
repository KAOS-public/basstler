"""
Forecasts from every past day with only what was known then, and writes each forecast
beside what happened.

Run with ``python experiments/plan_forecast/measure.py``.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import cached_property
from typing import Self

import numpy
from cases import (
    EXPERIMENT_DIRECTORY,
    FIRST_FORECAST_DAY,
    LAST_KNOWN_DAY,
    DateScope,
    HonestyCheck,
    LandedCount,
    NamedDate,
    RandomWalk,
    ReadingOrder,
    ReadingWalk,
    StockLanding,
)
from recommender_order import RecommenderOrder

from basstler.git.commands import GitCommandRunner
from basstler.github.repository import Repository
from basstler.plan.dependencies import ItemReference
from basstler.recommender.forecast.completion import CompletionForecast
from basstler.recommender.forecast.known_work import KnownWork, WorkStep
from basstler.recommender.forecast.pace import ONE_DAY, WorkHistory
from basstler.recommender.forecast.plan_history import (
    PlanHistory,
    SavedManifestReader,
)
from basstler.recommender.forecast.played_future import PlayedFuture
from basstler.recommender.forecast.pull_request_history import (
    PullRequestHistory,
    PullRequestLifetime,
)
from basstler.recommender.forecast.review_order import (
    PLAYED_DAY_COUNT,
    ReviewOrder,
)
from basstler.recommender.forecast.track_record import DoneByStatement, Forecaster
from basstler.text_file import TextFile

NOTES_COMMIT = "a2ba61091b536659ab6a6c0928b6725950319e6e"
"""
The commit of the public branch ``claude/personal-notes`` the plans are read at.
"""

GUESS_DAY_COUNT = 14
"""
How many days before a forecast the simple guess counts.
"""

READING_DAY_COUNT = 14
"""
How many days of really merged pull requests make up a reading budget.
"""

# %% what happened


@dataclass(frozen=True, kw_only=True)
class WhatHappened:
    """
    The whole history, for judging forecasts only.
    """

    history: WorkHistory
    """
    The plans and pull requests up to the last known day.
    """

    @classmethod
    def read(cls) -> Self:
        """
        :return: The history kept with the experiment and on the notes branch.
        """
        lines = TextFile(
            path=EXPERIMENT_DIRECTORY / "data" / "pull_requests.jsonl"
        ).read()
        return cls(
            history=WorkHistory(
                plan_history=PlanHistory(
                    repository=Repository(owner="KAOS-public", name="basstler"),
                    manifests=SavedManifestReader(
                        git=GitCommandRunner(
                            working_directory=EXPERIMENT_DIRECTORY.parents[1]
                        ),
                        notes_reference=NOTES_COMMIT,
                    ).read(),
                    last_day=LAST_KNOWN_DAY,
                ),
                pull_requests=PullRequestHistory(
                    pull_requests=tuple(
                        PullRequestLifetime.from_json(data=json.loads(line))
                        for line in lines.splitlines()
                    )
                ),
            )
        )

    @cached_property
    def landed_on_by_item(self) -> dict[ItemReference, date]:
        """
        The day each item that landed did, by the pull request it or its branch names.
        """
        pull_requests = self.history.pull_requests
        by_branch = {
            ItemReference(
                item_identifier=item.identifier, plan_id=manifest.plan.id
            ): pull_requests.by_head_branch_name[item.branch].number
            for manifest in self.history.plan_history.manifests
            if manifest.plan is not None
            for item in manifest.plan.items
            if item.branch in pull_requests.by_head_branch_name
        }
        numbers = by_branch | self.history.plan_history.pull_request_numbers_by_item(
            before=LAST_KNOWN_DAY + ONE_DAY
        )
        return {
            item: pull_requests.by_number[number].merged_on
            for item, number in numbers.items()
            if number in pull_requests.by_number
            and pull_requests.by_number[number].merged_on is not None
        }

    def landed_on(self, *, step: WorkStep) -> date | None:
        """
        :param step: A step known on some day.
        :return: The day it landed, ``None`` when it has not.
        """
        if step.is_opened:
            return self.history.pull_requests.by_number[
                step.pull_request.number
            ].merged_on
        return min(
            (
                self.landed_on_by_item[item]
                for item in step.items
                if item in self.landed_on_by_item
            ),
            default=None,
        )

    def has_landed(self, *, step: WorkStep, by: date) -> bool:
        """
        :param step: A step known on some day.
        :param by: A day.
        :return: Whether it had landed by the end of it.
        """
        landed_on = self.landed_on(step=step)
        return landed_on is not None and landed_on <= by

    def merged_between(
        self, *, first_day: date, day_count: int
    ) -> tuple[PullRequestLifetime, ...]:
        """
        :param first_day: The first of some days.
        :param day_count: How many days.
        :return: The pull requests merged on them, in the order they merged.
        """
        return tuple(
            sorted(
                (
                    known
                    for known in self.history.pull_requests.pull_requests
                    if known.merged_on is not None
                    and first_day
                    <= known.merged_on
                    < first_day + timedelta(days=day_count)
                ),
                key=lambda known: known.merged_at,
            )
        )


# %% a forecaster that remembers


@dataclass(frozen=True, kw_only=True)
class RememberingForecaster(Forecaster):
    """
    A forecaster that plays each day once, however often its dates are looked at.
    """

    statements_by_day: dict[date, tuple[DoneByStatement, ...]] = field(
        default_factory=dict
    )
    """
    What it said of single steps on each day played so far.
    """

    def statements_on_steps(self, *, day: date) -> tuple[DoneByStatement, ...]:
        """
        As :meth:`Forecaster.statements_on_steps`, played once for each day.
        """
        if day not in self.statements_by_day:
            self.statements_by_day[day] = super().statements_on_steps(day=day)
        return self.statements_by_day[day]


# %% counts and dates


@dataclass(frozen=True, kw_only=True)
class ForecastBacktest:
    """
    Compares how much lands, and by when, with what happened.
    """

    happened: WhatHappened
    """
    What happened.
    """

    def landed_counts(self, *, day_count: int) -> Iterator[LandedCount]:
        """
        :param day_count: How many days are forecast.
        :return: The rows of every day whose window is known, the whole repository's and
            each plan's.
        """
        for day in days_until(LAST_KNOWN_DAY - timedelta(days=day_count)):
            future = PlayedFuture.play(
                history=self.happened.history, day=day, day_count=day_count
            )
            guess_share = day_count / GUESS_DAY_COUNT
            merges = future.merged_counts.sum(axis=1)
            merged = self.happened.merged_between(first_day=day, day_count=day_count)
            yield LandedCount(
                made_on=day,
                day_count=day_count,
                plan_id=None,
                landed=len(merged),
                middle_forecast=float(numpy.median(merges)),
                at_least=at_least_in_nine_of_ten(merges),
                simple_guess=guess_share
                * len(
                    self.happened.merged_between(
                        first_day=day - timedelta(days=GUESS_DAY_COUNT),
                        day_count=GUESS_DAY_COUNT,
                    )
                ),
                open_step_count=None,
                already_open=sum(known.opened_on < day for known in merged),
            )
            yield from self._plan_counts(future=future, guess_share=guess_share)

    def _plan_counts(
        self, *, future: PlayedFuture, guess_share: float
    ) -> Iterator[LandedCount]:
        """
        :param future: The rest of the work, played from one day.
        :param guess_share: The forecast days as a share of those the guess counts.
        :return: A row for each plan with open steps.
        """
        day = future.work.day
        first_guess_day = day - timedelta(days=GUESS_DAY_COUNT)
        for plan_id, positions in future.work.positions_by_plan.items():
            forecast = CompletionForecast(future=future, positions=positions)
            counts = forecast.landed_counts_within(days=future.day_count)
            landing_days = [
                self.happened.landed_on(step=step) for step in forecast.steps
            ]
            yield LandedCount(
                made_on=day,
                day_count=future.day_count,
                plan_id=plan_id,
                landed=sum(
                    landed is not None
                    and landed < day + timedelta(days=future.day_count)
                    for landed in landing_days
                ),
                middle_forecast=float(numpy.median(counts)),
                at_least=at_least_in_nine_of_ten(counts),
                simple_guess=guess_share
                * sum(
                    item.plan_id == plan_id and first_guess_day <= landed_on < day
                    for item, landed_on in self.happened.landed_on_by_item.items()
                ),
                open_step_count=len(positions),
                already_open=None,
            )

    def named_dates(self, *, forecaster: Forecaster) -> Iterator[NamedDate]:
        """
        :param forecaster: What gives the dates.
        :return: Every 9-of-10 date that has passed, of plans and of single steps.
        """
        for day in days_until(LAST_KNOWN_DAY - ONE_DAY):
            future = forecaster.future_from(day=day)
            for plan_id, positions in future.work.positions_by_plan.items():
                yield from self._decided(
                    scope=DateScope.PLAN,
                    name=plan_id,
                    statements=forecaster.statements_of(
                        future=future, groups=(positions,)
                    ),
                )
            for statement in forecaster.statements_on_steps(day=day):
                yield from self._decided(
                    scope=DateScope.STEP,
                    name=statement.steps[0].name,
                    statements=(statement,),
                )

    def _decided(
        self, *, scope: DateScope, name: str, statements: tuple[DoneByStatement, ...]
    ) -> Iterator[NamedDate]:
        """
        :param scope: What the dates are given for.
        :param name: Its name.
        :param statements: The dates.
        :return: A row for each that has passed.
        """
        for statement in statements:
            if statement.done_by < LAST_KNOWN_DAY:
                yield NamedDate(
                    made_on=statement.made_on,
                    scope=scope,
                    name=name,
                    done_by=statement.done_by,
                    came_true=statement.came_true_in(history=self.happened.history),
                    had_landed=all(
                        self.happened.has_landed(step=step, by=statement.done_by)
                        for step in statement.steps
                    ),
                )

    def honesty_checks(self, *, forecaster: Forecaster) -> Iterator[HonestyCheck]:
        """
        :param forecaster: What gives the dates.
        :return: Whether the command would have printed a date on each day.
        """
        for day in days_until(LAST_KNOWN_DAY - ONE_DAY):
            record = forecaster.track_record_on(day=day)
            yield HonestyCheck(
                made_on=day,
                true_count=record.true_count,
                decided_count=record.decided_count,
                is_printed=record.is_honest,
            )


# %% reading orders


@dataclass(kw_only=True)
class ReadingRun:
    """
    Reads open pull requests one after another until a budget is used.
    """

    work: KnownWork
    """
    The work known on the day.
    """

    line_budget: int
    """
    The most lines to read.
    """

    skips_too_large: bool
    """
    Whether one larger than the rest of the budget is skipped, instead of ending it.
    """

    read_positions: list[int] = field(default_factory=list)
    """
    The steps read so far, in order.
    """

    skipped_positions: set[int] = field(default_factory=set)
    """
    The steps too large for what was left.
    """

    @property
    def read_line_count(self) -> int:
        """
        The lines read so far.
        """
        return sum(self.line_count(position) for position in self.read_positions)

    @property
    def freed_steps(self) -> tuple[WorkStep, ...]:
        """
        The steps that waited on something and wait on nothing any more, read or not.
        """
        read = set(self.read_positions)
        return tuple(
            step
            for position, step in enumerate(self.work.steps)
            if self.work.waits_on[position]
            and not step.is_held
            and read.issuperset(self.work.waits_on[position])
        )

    def line_count(self, position: int) -> int:
        """
        :param position: An open pull request's step.
        :return: Its lines.
        """
        return self.work.steps[position].pull_request.changed_line_count

    def rank_per_line(self, position: int, *, waiting: int) -> tuple[float, ...]:
        """
        :param position: An open pull request's step.
        :param waiting: How many steps count as waiting on it.
        :return: Its rank by those for each line, the smaller one first of two alike.
        """
        lines = self.line_count(position)
        return (-waiting / max(lines, 1), lines)

    def rank_waited_on(self, position: int) -> tuple[float, ...]:
        """
        :param position: An open pull request's step.
        :return: Its rank by size, one nothing unread waits on after all others.
        """
        return (self.unread_waiting_count(position) == 0, self.line_count(position))

    def directly_waiting_count(self, position: int) -> int:
        """
        :param position: A step.
        :return: How many steps wait on it themselves.
        """
        return sum(position in needed for needed in self.work.waits_on)

    def unread_waiting_count(self, position: int) -> int:
        """
        :param position: A step.
        :return: How many steps not read wait on it.
        """
        return len(set(self.work.waited_on_by[position]) - set(self.read_positions))

    def read_all(self, positions: list[int]) -> None:
        """
        :param positions: The steps to read whatever they wait on, in order.
        """
        self.read_positions.extend(positions)

    def read_by(self, *, rank: Callable[[int], tuple[float, ...]]) -> None:
        """
        Read the step that ranks lowest of those waiting on nothing unread, again and
        again.

        :param rank: The rank of a step, asked anew before each one read.
        """
        while readable := self._readable_positions():
            best = min(readable, key=rank)
            if self.read_line_count + self.line_count(best) <= self.line_budget:
                self.read_positions.append(best)
            elif self.skips_too_large:
                self.skipped_positions.add(best)
            else:
                return

    def _readable_positions(self) -> list[int]:
        """
        :return: The open pull requests neither read nor skipped that wait on nothing
            unread.
        """
        read = set(self.read_positions)
        return [
            position
            for position, step in enumerate(self.work.steps)
            if step.is_opened
            and position not in read | self.skipped_positions
            and read.issuperset(self.work.waits_on[position])
        ]


@dataclass(frozen=True, kw_only=True)
class ReadingBacktest:
    """
    Compares what each reading order frees on one past day.
    """

    happened: WhatHappened
    """
    What happened.
    """

    future: PlayedFuture
    """
    The rest of the work, played from the day.
    """

    @cached_property
    def really_merged_positions(self) -> list[int]:
        """
        The steps open on the day that merged within the budget's days, in order.
        """
        positions = self.future.work.positions_by_pull_request
        return [
            positions[known.number]
            for known in self.happened.merged_between(
                first_day=self.future.work.day, day_count=READING_DAY_COUNT
            )
            if known.number in positions
        ]

    @cached_property
    def review_ranks(self) -> dict[int, int]:
        """
        Where each open pull request stands in the ``review-next`` order.
        """
        work = self.future.work
        gains = ReviewOrder(future=self.future).pick(count=len(work.steps))
        return {
            work.positions_by_pull_request[gain.step.pull_request.number]: rank
            for rank, gain in enumerate(gains)
        }

    @cached_property
    def recommender_ranks(self) -> dict[ReadingOrder, dict[int, tuple[int, ...]]]:
        """
        :meth:`ranks_of_recommender`, without and with stacks counted.
        """
        return {
            ReadingOrder.RECOMMENDER: self.ranks_of_recommender(counts_stacks=False),
            ReadingOrder.RECOMMENDER_WITH_STACKS: self.ranks_of_recommender(
                counts_stacks=True
            ),
        }

    def ranks_of_recommender(
        self, *, counts_stacks: bool
    ) -> dict[int, tuple[int, ...]]:
        """
        :param counts_stacks: Whether stacked pull requests count as waiting.
        :return: Where each open pull request stands in the recommender's order, one it
            does not list after all it does, the smallest first.
        """
        work = self.future.work
        numbers = RecommenderOrder(
            history=self.happened.history, day=work.day, counts_stacks=counts_stacks
        ).ranked_numbers
        ranks = {number: rank for rank, number in enumerate(numbers)}
        return {
            position: (
                ranks.get(number, len(numbers)),
                work.steps[position].pull_request.changed_line_count,
            )
            for number, position in work.positions_by_pull_request.items()
        }

    def walks(self) -> Iterator[ReadingWalk]:
        """
        :return: A row for each order and way to end.
        """
        for skips_too_large in (False, True):
            for order in ReadingOrder:
                yield self._walk(order=order, skips_too_large=skips_too_large)

    def new_run(self, *, skips_too_large: bool) -> ReadingRun:
        """
        :param skips_too_large: Whether one too large for the budget is skipped.
        :return: A run that has read nothing, with the day's budget.
        """
        run = ReadingRun(
            work=self.future.work, line_budget=0, skips_too_large=skips_too_large
        )
        run.line_budget = sum(map(run.line_count, self.really_merged_positions))
        return run

    def random_walks(self, *, draw_count: int = 100) -> Iterator[RandomWalk]:
        """
        :param draw_count: How many random orders to read.
        :return: What they free on average, for each way to end.
        """
        random = numpy.random.default_rng(0)
        for skips_too_large in (False, True):
            runs = []
            for _ in range(draw_count):
                luck = random.random(len(self.future.work.steps))
                run = self.new_run(skips_too_large=skips_too_large)
                run.read_by(rank=lambda position, luck=luck: (luck[position],))
                runs.append(run)
            yield RandomWalk(
                made_on=self.future.work.day,
                skips_too_large=skips_too_large,
                draw_count=draw_count,
                read_line_count=sum(run.read_line_count for run in runs) / draw_count,
                freed_count=sum(len(run.freed_steps) for run in runs) / draw_count,
            )

    def stock_landing(self) -> StockLanding:
        """
        :return: How much of the day's known work landed within the budget's days.
        """
        work = self.future.work
        last_day = work.day + timedelta(days=READING_DAY_COUNT - 1)
        landed = [
            self.happened.has_landed(step=step, by=last_day) for step in work.steps
        ]
        opened = [step.is_opened for step in work.steps]
        return StockLanding(
            made_on=work.day,
            open_count=sum(opened),
            landed_open_count=sum(
                ended and is_open for ended, is_open in zip(landed, opened, strict=True)
            ),
            unopened_count=len(opened) - sum(opened),
            landed_unopened_count=sum(
                ended and not is_open
                for ended, is_open in zip(landed, opened, strict=True)
            ),
        )

    def _walk(self, *, order: ReadingOrder, skips_too_large: bool) -> ReadingWalk:
        """
        :param order: The order to read in.
        :param skips_too_large: Whether one too large for the budget is skipped.
        :return: What it freed.
        """
        work = self.future.work
        run = self.new_run(skips_too_large=skips_too_large)
        ranks: dict[ReadingOrder, Callable[[int], tuple[float, ...]]] = {
            ReadingOrder.OLDEST_FIRST: lambda position: (
                work.steps[position].pull_request.created_at.timestamp(),
            ),
            ReadingOrder.SMALLEST_FIRST: lambda position: (run.line_count(position),),
            ReadingOrder.REVIEW_NEXT: lambda position: (self.review_ranks[position],),
            ReadingOrder.MOST_WAITING_PER_LINE: lambda position: run.rank_per_line(
                position, waiting=run.unread_waiting_count(position)
            ),
            ReadingOrder.MOST_DIRECTLY_WAITING_PER_LINE: lambda position: (
                run.rank_per_line(
                    position, waiting=run.directly_waiting_count(position)
                )
            ),
            ReadingOrder.SMALLEST_WAITED_ON: run.rank_waited_on,
            **{
                known_order: ranks.__getitem__
                for known_order, ranks in self.recommender_ranks.items()
            },
        }
        if order is ReadingOrder.REALLY_MERGED:
            run.read_all(self.really_merged_positions)
        else:
            run.read_by(rank=ranks[order])
        return ReadingWalk(
            made_on=work.day,
            order=order,
            skips_too_large=skips_too_large,
            line_budget=run.line_budget,
            read_line_count=run.read_line_count,
            read_numbers=tuple(
                work.steps[position].pull_request.number
                for position in run.read_positions
            ),
            freed_count=len(run.freed_steps),
            freed_names=tuple(step.name for step in run.freed_steps),
            freed_and_landed_count=sum(
                self.happened.landed_on(step=step) is not None
                for step in run.freed_steps
            ),
        )


# %% running it


def days_until(last_day: date) -> Iterator[date]:
    """
    :param last_day: The last day to forecast on.
    :return: Every forecast day up to it.
    """
    day = FIRST_FORECAST_DAY
    while day <= last_day:
        yield day
        day += ONE_DAY


def at_least_in_nine_of_ten(counts: numpy.ndarray) -> int:
    """
    :param counts: A count for each run.
    :return: The largest number that 9 of 10 runs reach.
    """
    return int(numpy.quantile(counts, 0.1, method="lower"))


def measure() -> None:
    """
    Write every row.
    """
    happened = WhatHappened.read()
    backtest = ForecastBacktest(happened=happened)
    LandedCount.save(
        cases=[
            case
            for day_count in (7, 14)
            for case in backtest.landed_counts(day_count=day_count)
        ]
    )
    forecaster = RememberingForecaster(history=happened.history)
    NamedDate.save(cases=backtest.named_dates(forecaster=forecaster))
    HonestyCheck.save(cases=backtest.honesty_checks(forecaster=forecaster))
    measure_reading(happened=happened)


def measure_reading(*, happened: WhatHappened) -> None:
    """
    Write the rows on reading orders and on whether known work landed.

    :param happened: What happened.
    """
    backtests = [
        ReadingBacktest(
            happened=happened,
            future=PlayedFuture.play(
                history=happened.history, day=day, day_count=PLAYED_DAY_COUNT
            ),
        )
        for day in days_until(LAST_KNOWN_DAY - timedelta(days=READING_DAY_COUNT))
    ]
    ReadingWalk.save(cases=[walk for each in backtests for walk in each.walks()])
    RandomWalk.save(cases=[walk for each in backtests for walk in each.random_walks()])
    StockLanding.save(cases=[each.stock_landing() for each in backtests])


if __name__ == "__main__":
    measure()
