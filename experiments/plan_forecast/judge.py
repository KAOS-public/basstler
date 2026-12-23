"""
Computes every number of the report from the rows ``measure.py`` wrote. Run with
``python experiments/plan_forecast/judge.py``.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from statistics import mean, median

from cases import (
    DateScope,
    HonestyCheck,
    LandedCount,
    NamedDate,
    ReadingOrder,
    ReadingWalk,
    RecordedCase,
)

from basstler.standard_streams import StandardStreamHandler

logger = logging.getLogger(__name__)
"""
What the numbers are printed through.
"""


@dataclass(frozen=True, kw_only=True)
class Judgement:
    """
    The numbers of one group of forecast days.
    """

    takes_test_cases: bool
    """
    Whether the test dates are judged, instead of the development dates.
    """

    def report(self) -> None:
        """
        Print every number.
        """
        logger.info("\n%s DATES", "TEST" if self.takes_test_cases else "\nDEVELOPMENT")
        self._report_counts()
        self._report_dates()
        self._report_walks()

    def _chosen(self, cases: Iterable[RecordedCase]) -> list:
        """
        :param cases: Rows of one kind.
        :return: Those of this group of days.
        """
        return [case for case in cases if case.is_test_case is self.takes_test_cases]

    def _report_counts(self) -> None:
        """
        Print how the forecast counts compare with the simple guess (H1, H2).
        """
        counts = self._chosen(LandedCount.load())
        for day_count in (7, 14):
            of_window = [case for case in counts if case.day_count == day_count]
            merges = [case for case in of_window if case.plan_id is None]
            logger.info(
                "of %d merges within %d days, %d were of pull requests already open",
                sum(case.landed for case in merges),
                day_count,
                sum(case.already_open for case in merges),
            )
            self._report_count_group(
                name=f"merges of the repository within {day_count} days",
                cases=merges,
            )
            self._report_count_group(
                name=f"items landed per plan within {day_count} days",
                cases=[
                    case
                    for case in of_window
                    if case.plan_id is not None
                    and (case.landed > 0 or case.simple_guess > 0)
                ],
            )

    @staticmethod
    def _report_count_group(*, name: str, cases: list[LandedCount]) -> None:
        """
        :param name: What is counted.
        :param cases: The rows to compare.
        """
        forecast_errors = [abs(case.middle_forecast - case.landed) for case in cases]
        guess_errors = [abs(case.simple_guess - case.landed) for case in cases]
        capped_errors = [
            abs(min(case.simple_guess, case.open_step_count) - case.landed)
            for case in cases
            if case.open_step_count is not None
        ]
        logger.info(
            "%s: %d cases; 9-of-10 'at least' true in %s; median error forecast %.2f, "
            "guess %.2f (mean %.2f, %.2f); landed %d, forecast %.0f, guess %.0f%s",
            name,
            len(cases),
            share_text([case.landed >= case.at_least for case in cases]),
            median(forecast_errors),
            median(guess_errors),
            mean(forecast_errors),
            mean(guess_errors),
            sum(case.landed for case in cases),
            sum(case.middle_forecast for case in cases),
            sum(case.simple_guess for case in cases),
            f"; guess never above the open steps: median {median(capped_errors):.2f}, "
            f"mean {mean(capped_errors):.2f}"
            if capped_errors
            else "",
        )

    def _report_dates(self) -> None:
        """
        Print how often 9-of-10 dates came true, and how the check told them apart (H1,
        H4).
        """
        checks = self._chosen(HonestyCheck.load())
        printing_days = {check.made_on for check in checks if check.is_printed}
        logger.info(
            "the command prints a date on %d of %d days",
            len(printing_days),
            len(checks),
        )
        dates = self._chosen(NamedDate.load())
        for scope in DateScope:
            of_scope = [case for case in dates if case.scope is scope]
            printed = [case for case in of_scope if case.made_on in printing_days]
            withheld = [case for case in of_scope if case.made_on not in printing_days]
            logger.info(
                "9-of-10 dates of a %s: true in %s; printed: %s; withheld: %s",
                scope,
                *(
                    share_text([case.came_true for case in cases])
                    for cases in (of_scope, printed, withheld)
                ),
            )

    def _report_walks(self) -> None:
        """
        Print what each reading order freed for each 1,000 lines (H3).
        """
        walks = self._chosen(ReadingWalk.load())
        for skips_too_large in (False, True):
            logger.info(
                "reading, one too large for the budget %s:",
                "is skipped" if skips_too_large else "ends it",
            )
            for order in ReadingOrder:
                chosen = [
                    walk
                    for walk in walks
                    if walk.order is order and walk.skips_too_large is skips_too_large
                ]
                lines = sum(walk.read_line_count for walk in chosen)
                freed = sum(walk.freed_count for walk in chosen)
                landed = sum(walk.freed_and_landed_count for walk in chosen)
                logger.info(
                    "  %-22s %2d dates, %6d lines read, %4d pull requests; freed %3d = "
                    "%.2f per 1,000 lines; of them landed later %3d = %.2f",
                    order,
                    len(chosen),
                    lines,
                    sum(len(walk.read_numbers) for walk in chosen),
                    freed,
                    1000 * freed / lines,
                    landed,
                    1000 * landed / lines,
                )


def share_text(outcomes: list[bool]) -> str:
    """
    :param outcomes: Whether each case came true.
    :return: How many did, and their share.
    """
    if not outcomes:
        return "none of 0"
    return f"{sum(outcomes)} of {len(outcomes)} ({mean(outcomes):.0%})"


if __name__ == "__main__":
    logger.addHandler(StandardStreamHandler())
    logger.setLevel(logging.INFO)
    for takes_test_cases in (False, True):
        Judgement(takes_test_cases=takes_test_cases).report()
