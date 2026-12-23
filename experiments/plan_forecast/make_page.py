"""
Writes ``forecast.html``: the backtest's outcome, today's plans played through, and the
pull requests to review first. Run after ``measure.py`` with ``python experiments/plan_forecast/make_page.py``.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator
from dataclasses import asdict, dataclass, replace
from functools import cached_property

import numpy
from cases import (
    EXPERIMENT_DIRECTORY,
    FIRST_TEST_DAY,
    LAST_KNOWN_DAY,
    LandedCount,
    RandomWalk,
    ReadingOrder,
    ReadingWalk,
    StockLanding,
)
from judge import DayComparison, rate_per_thousand_lines
from measure import NOTES_COMMIT, ReadingRun, WhatHappened
from recommender_order import RecommenderOrder

from basstler.recommender.forecast.completion import CompletionForecast
from basstler.recommender.forecast.pace import ONE_DAY
from basstler.recommender.forecast.played_future import PlayedFuture
from basstler.recommender.forecast.track_record import Forecaster
from basstler.text_file import TextFile

PAGE_DATA_MARK = "__PAGE_DATA__"
"""
What stands in the template for the page's data.
"""


@dataclass(frozen=True, kw_only=True)
class PlanRow:
    """
    One plan's open steps, played through.
    """

    name: str
    """
    The plan's id.
    """

    open_steps: int
    """
    How many of its steps have not landed.
    """

    landing_low: int
    """
    How many land in all but one of ten runs.
    """

    landing_middle: float
    """
    How many land in half of the runs.
    """

    landing_high: int
    """
    How many land in only one of ten runs.
    """

    done_share: float
    """
    In which share of the runs all of them land.
    """


@dataclass(frozen=True, kw_only=True)
class ReviewRow:
    """
    One pull request to review.
    """

    number: int
    """
    Its number.
    """

    title: str
    """
    Its title.
    """

    lines: int
    """
    The lines it changes.
    """

    waiting: int
    """
    How many steps wait on it.
    """

    recommender_place: int | None
    """
    Its place in the existing recommender's order, ``None`` when that does not list it.
    """


@dataclass(frozen=True, kw_only=True)
class OrderRow:
    """
    What one reading order set free on the test dates.
    """

    name: str
    """
    The order.
    """

    freed_per_thousand_lines: float
    """
    The steps set free for each 1,000 lines read.
    """

    different_step_count: int | None
    """
    How many different steps it set free, ``None`` for random orders.
    """

    against_recommender: str | None
    """
    On how many days it set free more, as many and fewer steps than the existing
    recommender, ``None`` when not compared.
    """


@dataclass(frozen=True, kw_only=True)
class OpenShare:
    """
    How many of the pull requests open on some days merged in the 14 days after.
    """

    merged_count: int
    """
    How many merged.
    """

    open_count: int
    """
    How many were open.
    """

    @classmethod
    def of_dates(cls, *, are_test_dates: bool) -> OpenShare:
        """
        :param are_test_dates: Whether of the test dates, instead of those the model was
            chosen on.
        :return: The sums over those dates.
        """
        stocks = [
            stock
            for stock in StockLanding.load()
            if stock.is_test_case is are_test_dates
        ]
        return cls(
            merged_count=sum(stock.landed_open_count for stock in stocks),
            open_count=sum(stock.open_count for stock in stocks),
        )


@dataclass(frozen=True, kw_only=True)
class ForecastPage:
    """
    The page, made from the files kept with the experiment.
    """

    happened: WhatHappened
    """
    The history.
    """

    shown_pull_request_count: int = 5
    """
    How many pull requests to review are shown.
    """

    @cached_property
    def forecaster(self) -> Forecaster:
        """
        A forecaster that knows everything up to when the data was read.
        """
        history = self.happened.history
        return Forecaster(
            history=replace(
                history,
                plan_history=replace(
                    history.plan_history, last_day=LAST_KNOWN_DAY + ONE_DAY
                ),
            )
        )

    @cached_property
    def future(self) -> PlayedFuture:
        """
        The rest of the work, played from then.
        """
        return self.forecaster.future_from(day=LAST_KNOWN_DAY + ONE_DAY)

    def plan_rows(self) -> Iterator[PlanRow]:
        """
        :return: Every plan with open steps.
        """
        for plan_id, positions in self.future.work.positions_by_plan.items():
            forecast = CompletionForecast(future=self.future, positions=positions)
            counts = forecast.landed_counts_within(days=self.future.day_count)
            low, middle, high = numpy.quantile(counts, (0.1, 0.5, 0.9))
            yield PlanRow(
                name=plan_id,
                open_steps=len(positions),
                landing_low=int(low),
                landing_middle=float(middle),
                landing_high=int(high),
                done_share=float((counts == len(positions)).mean()),
            )

    def review_rows(self) -> Iterator[ReviewRow]:
        """
        :return: The smallest pull requests that anything waits on, each picked as if
            those before it had merged.
        """
        work = self.future.work
        run = ReadingRun(work=work, line_budget=sys.maxsize, skips_too_large=False)
        waiting_counts: dict[int, int] = {}

        def rank(position: int) -> tuple[float, ...]:
            """
            :param position: An open pull request's step.
            :return: Its rank, once how much waits on it is noted.
            """
            waiting_counts[position] = run.unread_waiting_count(position)
            return run.rank_waited_on(position)

        run.read_by(rank=rank)
        numbers = RecommenderOrder(
            history=self.forecaster.history, day=work.day, counts_stacks=False
        ).ranked_numbers
        places = {number: place for place, number in enumerate(numbers, start=1)}
        for position in run.read_positions[: self.shown_pull_request_count]:
            pull_request = work.steps[position].pull_request
            yield ReviewRow(
                number=pull_request.number,
                title=pull_request.title,
                lines=pull_request.changed_line_count,
                waiting=waiting_counts[position],
                recommender_place=places.get(pull_request.number),
            )

    @staticmethod
    def order_rows() -> Iterator[OrderRow]:
        """
        :return: Every order shown, on the test dates, one too large being skipped.
        """
        walks = [
            walk
            for walk in ReadingWalk.load()
            if walk.is_test_case and walk.skips_too_large
        ]
        comparison = DayComparison(walks=walks)
        for order in ReadingOrder:
            if order is ReadingOrder.RECOMMENDER_WITH_STACKS:
                continue
            chosen = [walk for walk in walks if walk.order is order]
            yield OrderRow(
                name=order,
                freed_per_thousand_lines=rate_per_thousand_lines(chosen),
                different_step_count=len(
                    {name for walk in chosen for name in walk.freed_names}
                ),
                against_recommender=comparison.days_won(
                    order=order, other=ReadingOrder.RECOMMENDER
                )
                if order is not ReadingOrder.RECOMMENDER
                else None,
            )
        yield OrderRow(
            name="random",
            freed_per_thousand_lines=rate_per_thousand_lines(
                [
                    walk
                    for walk in RandomWalk.load()
                    if walk.is_test_case and walk.skips_too_large
                ]
            ),
            different_step_count=None,
            against_recommender=None,
        )

    def write(self) -> None:
        """
        Write the page beside its template.
        """
        record = self.forecaster.track_record_on(day=self.future.work.day)
        data = {
            "notes_commit": NOTES_COMMIT,
            "first_test_day": FIRST_TEST_DAY.isoformat(),
            "read_on": LAST_KNOWN_DAY.isoformat(),
            "played_days": self.future.day_count,
            "earlier_true": record.true_count,
            "earlier_decided": record.decided_count,
            "is_honest": record.is_honest,
            "windows": [
                case.to_json()
                for case in LandedCount.load()
                if case.plan_id is None and case.day_count == 14
            ],
            "plans": [asdict(row) for row in self.plan_rows()],
            "reviews": [asdict(row) for row in self.review_rows()],
            "orders": [asdict(row) for row in self.order_rows()],
            "open_before": asdict(OpenShare.of_dates(are_test_dates=False)),
            "open_after": asdict(OpenShare.of_dates(are_test_dates=True)),
        }
        template = TextFile(path=EXPERIMENT_DIRECTORY / "page_template.html").read()
        TextFile(path=EXPERIMENT_DIRECTORY / "forecast.html").write(
            text=template.replace(
                PAGE_DATA_MARK, json.dumps(data).replace("</", "<\\/")
            )
        )


if __name__ == "__main__":
    ForecastPage(happened=WhatHappened.read()).write()
