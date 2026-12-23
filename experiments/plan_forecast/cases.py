"""
The rows the backtest writes, one file for each kind, and how they are kept.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Self

from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

EXPERIMENT_DIRECTORY = Path(__file__).parent
"""
Where the experiment's files are.
"""

FIRST_FORECAST_DAY = date(2026, 11, 2)
"""
The first day a forecast is made on.
"""

FIRST_TEST_DAY = date(2026, 11, 23)
"""
The first day no choice in the model was made on.
"""

LAST_KNOWN_DAY = date(2026, 12, 23)
"""
The day whose first moment is the last one known.
"""


# %% one row


class RecordedCase(ValidatedJSONModel):
    """
    One comparison of a forecast made on a past day with what happened.
    """

    made_on: date
    """
    The day the forecast was made on.
    """

    @property
    def is_test_case(self) -> bool:
        """
        Whether no choice in the model was made on its day.
        """
        return self.made_on >= FIRST_TEST_DAY

    @classmethod
    def file(cls) -> TextFile:
        """
        :return: Where the rows of this kind are kept, one JSON object a line.
        """
        return TextFile(path=EXPERIMENT_DIRECTORY / "results" / f"{cls.__name__}.jsonl")

    @classmethod
    def save(cls, *, cases: Iterable[Self]) -> None:
        """
        :param cases: The rows to keep instead of those kept so far.
        """
        cls.file().write(
            text="".join(f"{json.dumps(case.to_json())}\n" for case in cases)
        )

    @classmethod
    def load(cls) -> list[Self]:
        """
        :return: The rows kept.
        """
        return [
            cls.from_json(data=json.loads(line))
            for line in cls.file().read().splitlines()
        ]


# %% how much lands


class LandedCount(RecordedCase):
    """
    How much landed within some days, beside the forecast and the simple guess.
    """

    day_count: int
    """
    How many days were forecast.
    """

    plan_id: str | None
    """
    The plan whose items are counted, ``None`` for merges of the whole repository.
    """

    landed: int
    """
    How many really landed.
    """

    middle_forecast: float
    """
    How many land in half of the runs.
    """

    at_least: int
    """
    How many land in 9 of 10 runs at least.
    """

    simple_guess: float
    """
    As many a day as in the 14 days before.
    """

    open_step_count: int | None
    """
    How many steps of the plan were known, ``None`` for the whole repository.
    """

    already_open: int | None
    """
    How many of the merged pull requests were open on the day, ``None`` for a plan.
    """


# %% by when work is done


class DateScope(StrEnum):
    """
    What a 9-of-10 date was given for.
    """

    PLAN = "plan"
    """
    Every open item of a plan.
    """

    STEP = "step"
    """
    One pull request or item.
    """


class NamedDate(RecordedCase):
    """
    A 9-of-10 date that has passed.
    """

    scope: DateScope
    """
    What it was given for.
    """

    name: str
    """
    The plan's id, or the step's name.
    """

    done_by: date
    """
    The date.
    """

    came_true: bool
    """
    Whether the work was done or taken out of the plans by the end of it.
    """

    had_landed: bool
    """
    Whether all of it had landed by then.
    """


class HonestyCheck(RecordedCase):
    """
    What the command found on one day when it checked its own earlier dates.
    """

    true_count: int
    """
    How many of them came true.
    """

    decided_count: int
    """
    How many had passed.
    """

    is_printed: bool
    """
    Whether the command would have printed a date that day.
    """


# %% what reading in an order frees


class ReadingOrder(StrEnum):
    """
    An order to read open pull requests in.
    """

    REALLY_MERGED = "really merged"
    """
    As they were really merged.
    """

    OLDEST_FIRST = "oldest first"
    """
    The one opened longest ago first.
    """

    SMALLEST_FIRST = "smallest first"
    """
    The fewest lines first.
    """

    REVIEW_NEXT = "review-next"
    """
    As ``basstler plan review-next`` gives them.
    """

    MOST_WAITING_PER_LINE = "most waiting per line"
    """
    The most steps waiting on it for each line first, without playing anything.
    """

    MOST_DIRECTLY_WAITING_PER_LINE = "most directly waiting per line"
    """
    The same, counting only the steps that wait on it themselves.
    """

    SMALLEST_WAITED_ON = "smallest waited on"
    """
    The fewest lines first among those anything waits on, then the fewest of the rest.
    """

    RECOMMENDER = "existing recommender"
    """
    As the recommender ranked them on that day, then those it does not list.
    """

    RECOMMENDER_WITH_STACKS = "existing recommender, stacks counted"
    """
    The same, with the pull requests stacked on one counted as waiting on it.
    """


class ReadingWalk(RecordedCase):
    """
    What was freed by reading in one order until the budget was used.
    """

    order: ReadingOrder
    """
    The order.
    """

    skips_too_large: bool
    """
    Whether a pull request larger than the rest of the budget is skipped, instead of
    ending the walk.
    """

    line_budget: int
    """
    The lines of the pull requests that really merged in the next 14 days.
    """

    read_line_count: int
    """
    How many of them were used.
    """

    read_numbers: tuple[int, ...]
    """
    The pull requests read, in order.
    """

    freed_count: int
    """
    How many steps wait on nothing any more.
    """

    freed_names: tuple[str, ...]
    """
    Their names.
    """

    freed_and_landed_count: int
    """
    How many of those really landed later.
    """


class RandomWalk(RecordedCase):
    """
    What reading in random orders freed on average: what chance alone does.
    """

    skips_too_large: bool
    """
    As :attr:`ReadingWalk.skips_too_large`.
    """

    draw_count: int
    """
    How many random orders were read.
    """

    read_line_count: float
    """
    The lines read, averaged over the draws.
    """

    freed_count: float
    """
    The steps that wait on nothing any more, averaged over the draws.
    """


# %% whether known work lands at all


class StockLanding(RecordedCase):
    """
    How much of the work known on one day landed in the 14 days after it.
    """

    open_count: int
    """
    How many pull requests were open.
    """

    landed_open_count: int
    """
    How many of them merged.
    """

    unopened_count: int
    """
    How many plan steps had no open pull request.
    """

    landed_unopened_count: int
    """
    How many of them landed.
    """
