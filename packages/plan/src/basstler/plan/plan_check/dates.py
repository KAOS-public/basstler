"""
Dates in the plans that have passed.
"""

from __future__ import annotations

import calendar
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime
from enum import IntEnum, StrEnum
from functools import cache

from basstler.class_property import classproperty
from basstler.plan.plan_check.faults import FaultFinder
from basstler.plan.plan_check.finding import (
    Certainty,
    Evidence,
    FaultKind,
    Outcome,
)
from basstler.plan.plan_check.written_plans import DatedText, OpenPlans
from basstler.regular_expression import (
    CharacterClass,
    CharacterSet,
    RegularExpression,
    Separator,
)

# %% how a date is written


class Month(IntEnum):
    """
    The months, whose names a text writes out or cuts to three letters.
    """

    JANUARY = 1
    """
    January.
    """

    FEBRUARY = 2
    """
    February.
    """

    MARCH = 3
    """
    March.
    """

    APRIL = 4
    """
    April.
    """

    MAY = 5
    """
    May.
    """

    JUNE = 6
    """
    June.
    """

    JULY = 7
    """
    July.
    """

    AUGUST = 8
    """
    August.
    """

    SEPTEMBER = 9
    """
    September.
    """

    OCTOBER = 10
    """
    October.
    """

    NOVEMBER = 11
    """
    November.
    """

    DECEMBER = 12
    """
    December.
    """

    @property
    def full_name(self) -> str:
        """
        The month as a text writes it out.
        """
        return self.name.capitalize()

    @property
    def short_name(self) -> str:
        """
        The month cut to three letters.
        """
        return self.full_name[:3]

    @classproperty
    def piece(cls) -> RegularExpression:
        """
        The pattern of a month's name.
        """
        return RegularExpression.either(
            *(month.full_name for month in cls), *(month.short_name for month in cls)
        )

    @classmethod
    def named(cls, *, text: str) -> Month:
        """
        :param text: A month's name, written out or cut.
        :return: The month.
        """
        return next(month for month in cls if text.startswith(month.short_name))


class DateGroup(StrEnum):
    """
    The parts of a date.
    """

    YEAR = "year"
    """
    The year, where it is written.
    """

    MONTH = "month"
    """
    The month: digits in an ISO date, a name in another.
    """

    DAY = "day"
    """
    The day of the month.
    """

    LAST_MONTH = "last_month"
    """
    The month a range ends in, where that is another.
    """

    LAST_DAY = "last_day"
    """
    The day a range ends on.
    """


@dataclass(frozen=True, kw_only=True)
class WrittenDate:
    """
    A date a text names, the last day of a range.
    """

    day: date
    """
    The day.
    """

    sentence: str
    """
    The sentence naming it.
    """

    @staticmethod
    @cache
    def patterns() -> tuple[re.Pattern[str], ...]:
        """
        :return: The patterns of an ISO date, of one opening with the month, which may
            be a range, and of one opening with the day.
        """
        one_or_two_digits = CharacterClass.DIGIT.repeated(minimum=1, maximum=2)
        two_digits = CharacterClass.DIGIT.repeated(minimum=2, maximum=2)
        year = CharacterClass.DIGIT.repeated(minimum=4, maximum=4).captured_as(
            group=DateGroup.YEAR
        )
        range_end = RegularExpression.sequence(
            Separator.SPACE.zero_or_more(),
            CharacterSet.any_of("\N{EN DASH}-"),
            Separator.SPACE.zero_or_more(),
            RegularExpression.sequence(
                Month.piece.captured_as(group=DateGroup.LAST_MONTH), Separator.SPACE
            ).optional(),
            one_or_two_digits.captured_as(group=DateGroup.LAST_DAY),
        )
        iso = RegularExpression.sequence(
            year,
            "-",
            two_digits.captured_as(group=DateGroup.MONTH),
            "-",
            two_digits.captured_as(group=DateGroup.DAY),
        )
        month_first = RegularExpression.sequence(
            Month.piece.captured_as(group=DateGroup.MONTH),
            Separator.SPACE,
            one_or_two_digits.captured_as(group=DateGroup.DAY),
            range_end.optional(),
            RegularExpression.sequence(
                RegularExpression.literal(text=",").optional(), Separator.SPACE, year
            ).optional(),
        )
        day_first = RegularExpression.sequence(
            one_or_two_digits.captured_as(group=DateGroup.DAY),
            Separator.SPACE,
            Month.piece.captured_as(group=DateGroup.MONTH),
            RegularExpression.sequence(Separator.SPACE, year).optional(),
        )
        beside = CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "/-")
        return tuple(
            RegularExpression.sequence(
                RegularExpression.negative_lookbehind(piece=beside),
                written,
                RegularExpression.negative_lookahead(piece=beside),
            ).compiled()
            for written in (iso, month_first, day_first)
        )

    @classmethod
    def all_in(cls, *, text: DatedText) -> Iterator[WrittenDate]:
        """
        :param text: A text.
        :return: Every date it names that the calendar has. One without a year is the
            nearest to when the text was written.
        """
        for pattern in cls.patterns():
            for match in pattern.finditer(text.text):
                day = cls.last_day(
                    parts=match.groupdict(), written_on=text.written_at.date()
                )
                if day is not None:
                    yield cls(
                        day=day,
                        sentence=text.sentence_around(
                            start=match.start(), end=match.end()
                        ),
                    )

    @classmethod
    def last_day(cls, *, parts: dict[str, str | None], written_on: date) -> date | None:
        """
        :param parts: A date's parts, by :class:`DateGroup`.
        :param written_on: When it was written.
        :return: The date, the last day of a range, ``None`` where no such day exists.
        """
        month_text = parts.get(DateGroup.LAST_MONTH) or parts[DateGroup.MONTH]
        month = (
            int(month_text) if month_text.isdigit() else Month.named(text=month_text)
        )
        day = int(parts.get(DateGroup.LAST_DAY) or parts[DateGroup.DAY])
        year = parts[DateGroup.YEAR]
        years = (
            [int(year)] if year else [written_on.year + offset for offset in (-1, 0, 1)]
        )
        possible = [
            date(year, month, day)
            for year in years
            if month in set(Month) and 1 <= day <= calendar.monthrange(year, month)[1]
        ]
        return min(possible, key=lambda one: abs(one - written_on), default=None)


# %% the fault


@dataclass(frozen=True, kw_only=True)
class PassedDateFinder(FaultFinder):
    """
    Finds texts naming a day that was ahead when they were written and has passed, while
    an item they are about is open.
    """

    moment: datetime
    """
    When the plans are checked.
    """

    @classproperty
    def kind(cls) -> FaultKind:
        return FaultKind.DATE_PASSED

    @classproperty
    def proposal(cls) -> str:
        return "Say what became of it: give what is still open a new date, or none."

    def find(self, *, plans: OpenPlans) -> Iterator[Outcome]:
        for plan_part in plans.parts:
            if not plan_part.open_items:
                continue
            passed = [
                written
                for text in plan_part.texts
                for written in WrittenDate.all_in(text=text)
                if text.written_at.date() < written.day < self.moment.date()
            ]
            if passed:
                yield self.finding(
                    part=plan_part.reference_text,
                    evidence=tuple(
                        dict.fromkeys(
                            Evidence(
                                quote=written.sentence,
                                identity=f"{written.day.isoformat()} {written.sentence}",
                            )
                            for written in passed
                        )
                    ),
                    certainty=Certainty.LIKELY,
                )
