"""
The days a text names, as people write them.
"""

from __future__ import annotations

import re
from calendar import monthrange
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from basstler.regular_expression import (
    Anchor,
    CharacterRange,
    RegularExpression,
    Separator,
)

# %% the words looked for


class MonthName(StrEnum):
    """
    The months, in order.
    """

    JANUARY = "January"
    FEBRUARY = "February"
    MARCH = "March"
    APRIL = "April"
    MAY = "May"
    JUNE = "June"
    JULY = "July"
    AUGUST = "August"
    SEPTEMBER = "September"
    OCTOBER = "October"
    NOVEMBER = "November"
    DECEMBER = "December"

    @property
    def abbreviation(self) -> str:
        """
        Its first three letters.
        """
        return self.value[:3]

    @classmethod
    def number_of(cls, *, text: str) -> int:
        """
        :param text: A month's name or abbreviation.
        :return: Its number, 1 for January.
        """
        return 1 + [month.abbreviation for month in cls].index(text[:3])


class DayPart(StrEnum):
    """
    The named parts of a written day.
    """

    DAY = "day"
    MONTH = "month"
    YEAR = "year"


# %% the patterns

WRITTEN_YEAR = RegularExpression.sequence(
    "20", CharacterRange.ASCII_DIGIT.repeated(minimum=2, maximum=2)
)
"""
A year of this century.
"""

ONE_OR_TWO_DIGITS = CharacterRange.ASCII_DIGIT.repeated(minimum=1, maximum=2)
"""
The number of a day or a month.
"""

NUMBERED_DAY = RegularExpression.sequence(
    Anchor.WORD_BOUNDARY,
    WRITTEN_YEAR.captured_as(group=DayPart.YEAR),
    "-",
    ONE_OR_TWO_DIGITS.captured_as(group=DayPart.MONTH),
    "-",
    ONE_OR_TWO_DIGITS.captured_as(group=DayPart.DAY),
    Anchor.WORD_BOUNDARY,
).compiled()
"""
A day such as ``2030-01-24``.
"""

NAMED_DAY = RegularExpression.sequence(
    Anchor.WORD_BOUNDARY,
    ONE_OR_TWO_DIGITS.captured_as(group=DayPart.DAY),
    Separator.SPACE,
    RegularExpression.either(
        *MonthName, *(month.abbreviation for month in MonthName)
    ).captured_as(group=DayPart.MONTH),
    Anchor.WORD_BOUNDARY,
    RegularExpression.sequence(
        Separator.SPACE, WRITTEN_YEAR.captured_as(group=DayPart.YEAR)
    ).optional(),
).compiled()
"""
A day such as ``24 January``, with or without its year.
"""

# %% one day


@dataclass(frozen=True, kw_only=True)
class WrittenDay:
    """
    A day as a text names it.
    """

    day: date
    """
    The day.
    """

    start: int
    """
    Where its name begins in the text.
    """

    @classmethod
    def every_in(cls, *, text: str, written_on: date) -> Iterator[WrittenDay]:
        """
        :param text: A text.
        :param written_on: The day it was written, from which a day without its year is
            the next one of that name.
        :return: Each day the text names, those written in numbers first.
        """
        for pattern in (NUMBERED_DAY, NAMED_DAY):
            for found in pattern.finditer(text):
                day = cls._day_of(found=found, written_on=written_on)
                if day is not None:
                    yield cls(day=day, start=found.start())

    @staticmethod
    def _day_of(*, found: re.Match[str], written_on: date) -> date | None:
        """
        :param found: A match of :data:`NUMBERED_DAY` or :data:`NAMED_DAY`.
        :param written_on: The day the text was written.
        :return: The day, of the first year it can mean when it names none; ``None``
            for one no month has.
        """
        month_text = found[DayPart.MONTH]
        month = (
            int(month_text)
            if month_text.isdecimal()
            else MonthName.number_of(text=month_text)
        )
        day = int(found[DayPart.DAY])
        is_next_year = (month, day) < (written_on.month, written_on.day)
        year = int(found[DayPart.YEAR] or written_on.year + is_next_year)
        if not 1 <= month <= 12 or not 1 <= day <= monthrange(year, month)[1]:
            return None
        return date(year, month, day)
