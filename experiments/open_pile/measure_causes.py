"""
Which things known when a pull request was opened go with it getting stuck (hypothesis
H4), from ``data/starts.jsonl``.

Usage: ``python measure_causes.py [even|odd]``.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass

from record_starts import PullRequestStart
from recorded import Half, RecordedFile

LARGE = 1500
"""
The number of lines from which a pull request counts as large, as in the rules.
"""

# %% one sign


@dataclass(frozen=True, kw_only=True)
class EarlySign:
    """
    Something that can be seen when work starts.
    """

    description: str
    """
    What it is.
    """

    marks: Callable[[PullRequestStart], bool]
    """
    Whether a pull request shows it.
    """

    def line(self, *, starts: list[PullRequestStart]) -> str:
        """
        :param starts: Pull requests.
        :return: How many of those with and without the sign got stuck or merged within a
            day.
        """
        marked = [start for start in starts if self.marks(start)]
        others = [start for start in starts if not self.marks(start)]
        stuck, stuck_others = (
            sum(start.stuck for start in group) for group in (marked, others)
        )
        quick, quick_others = (
            sum(start.quick for start in group) for group in (marked, others)
        )
        share = stuck / max(1, len(marked))
        share_of_others = stuck_others / max(1, len(others))
        factor = share / share_of_others if share_of_others else float("inf")
        return (
            f"{self.description}: stuck {stuck}/{len(marked)} ({share:.0%}), others "
            f"{stuck_others}/{len(others)} ({share_of_others:.0%}), factor "
            f"{factor:.1f}; holds {stuck / max(1, stuck + stuck_others):.0%} of the "
            f"stuck ones; merged within a day {quick}/{len(marked)}, others "
            f"{quick_others}/{len(others)}"
        )


SIGNS = (
    EarlySign(
        description="built on another open pull request",
        marks=lambda start: start.open_below > 0,
    ),
    EarlySign(
        description="built on two or more open ones",
        marks=lambda start: start.open_below > 1,
    ),
    EarlySign(
        description=f"{LARGE} lines or more after a day",
        marks=lambda start: start.first_day_line_count >= LARGE,
    ),
    EarlySign(
        description="500 lines or more after a day",
        marks=lambda start: start.first_day_line_count >= LARGE / 3,
    ),
    EarlySign(
        description="built on an open one, or large",
        marks=lambda start: start.open_below > 0 or start.first_day_line_count >= LARGE,
    ),
    EarlySign(
        description="recorded in a plan",
        marks=lambda start: start.in_plan,
    ),
    EarlySign(
        description="not labelled as a fix",
        marks=lambda start: not start.is_fix,
    ),
    EarlySign(
        description="20 or more others open",
        marks=lambda start: start.open_count >= 20,
    ),
)
"""
The signs asked about.
"""


def main() -> None:
    """
    Print each sign's line for one half.
    """
    half = Half[sys.argv[1].upper()]
    starts = [
        PullRequestStart.from_json(data=entry)
        for entry in RecordedFile(file_name="starts.jsonl").entries
    ]
    asked = [start for start in starts if start.number % len(Half) == half]
    print(
        f"{len(asked)} pull requests, {sum(start.stuck for start in asked)} stuck, "
        f"{sum(start.quick for start in asked)} merged within a day"
    )
    for sign in SIGNS:
        print(sign.line(starts=asked))


if __name__ == "__main__":
    main()
