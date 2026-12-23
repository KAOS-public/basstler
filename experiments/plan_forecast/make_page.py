"""
Writes ``forecast.html``: the backtest's outcome, today's plans played through, and the
pull requests to review first. Run with ``python experiments/plan_forecast/make_page.py``.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import asdict, dataclass, replace
from functools import cached_property

import numpy
from cases import (
    EXPERIMENT_DIRECTORY,
    FIRST_TEST_DAY,
    LAST_KNOWN_DAY,
    LandedCount,
    ReadingOrder,
    ReadingWalk,
)
from measure import NOTES_COMMIT, ReadingRun, WhatHappened

from basstler.recommender.forecast.completion import CompletionForecast
from basstler.recommender.forecast.pace import ONE_DAY
from basstler.recommender.forecast.played_future import PlayedFuture
from basstler.recommender.forecast.review_order import ReviewOrder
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

    days_saved: float
    """
    How much earlier those land, added together.
    """

    plain_rank: int
    """
    Its place when ranked by waiting steps per line alone.
    """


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
        :return: The pull requests to review first, the best first.
        """
        work = self.future.work
        plain = ReadingRun(work=work, line_budget=10**9, skips_too_large=False)
        plain.read_by(
            rank=lambda position: (
                -plain.unread_waiting_count(position)
                / max(plain.line_count(position), 1),
                plain.line_count(position),
            )
        )
        future = PlayedFuture.play(
            history=self.forecaster.history, day=work.day, day_count=28
        )
        for gain in ReviewOrder(future=future).pick(
            count=self.shown_pull_request_count
        ):
            pull_request = gain.step.pull_request
            position = work.positions_by_pull_request[pull_request.number]
            yield ReviewRow(
                number=pull_request.number,
                title=pull_request.title,
                lines=pull_request.changed_line_count,
                waiting=len(gain.waiting_steps),
                days_saved=gain.days_saved,
                plain_rank=plain.read_positions.index(position) + 1,
            )

    def write(self) -> None:
        """
        Write the page beside its template.
        """
        record = self.forecaster.track_record_on(day=self.future.work.day)
        walks = [
            walk
            for walk in ReadingWalk.load()
            if walk.is_test_case and not walk.skips_too_large
        ]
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
            "orders": [
                {
                    "name": order,
                    "freed": sum(w.freed_count for w in walks if w.order is order),
                    "lines": sum(w.read_line_count for w in walks if w.order is order),
                }
                for order in ReadingOrder
            ],
        }
        template = TextFile(path=EXPERIMENT_DIRECTORY / "page_template.html").read()
        TextFile(path=EXPERIMENT_DIRECTORY / "forecast.html").write(
            text=template.replace(
                PAGE_DATA_MARK, json.dumps(data).replace("</", "<\\/")
            )
        )


if __name__ == "__main__":
    ForecastPage(happened=WhatHappened.read()).write()
