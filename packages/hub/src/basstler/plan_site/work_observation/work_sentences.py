"""
What the sentences of a plan item say that no field of a plan holds: the days it names,
and the work that replaced it.
"""

from __future__ import annotations

import re
from calendar import monthrange
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from basstler.recommender.observations import (
    DateMeaning,
    ObservationCertainty,
    ObservedDate,
)
from basstler.regular_expression import (
    Anchor,
    CharacterRange,
    CharacterSet,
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


class DeadlineCue(StrEnum):
    """
    The words of a sentence whose day is a deadline.
    """

    DEADLINE = "deadline"
    DUE = "due"
    FREEZE = "freeze"
    SUBMISSION = "submission"


class EventCue(StrEnum):
    """
    The words of a sentence whose day is one something takes place on.
    """

    CONFERENCE = "conference"
    MEETING = "meeting"
    TALK = "talk"
    VISIT = "visit"
    WORKSHOP = "workshop"


class TargetCue(StrEnum):
    """
    The words right before a day the plan means to be done by.
    """

    BEFORE = "before"
    BY = "by"
    UNTIL = "until"


class ReplacementCue(StrEnum):
    """
    The words before the name of what replaced some work, or what it replaced.
    """

    REPLACED = "superseded by"
    REPLACES = "supersedes"


class SentenceGroup(StrEnum):
    """
    The named parts of what a sentence is searched for.
    """

    DAY = "day"
    MONTH = "month"
    YEAR = "year"
    NUMBER = "number"


# %% the patterns

SENTENCE_BREAK = RegularExpression.either(
    RegularExpression.sequence(
        RegularExpression.lookbehind(piece=CharacterSet.any_of(".!?")),
        Separator.WHITESPACE.one_or_more(),
    ),
    RegularExpression.sequence(
        Separator.LINE_BREAK,
        Separator.WHITESPACE.zero_or_more(),
        CharacterSet.any_of("-*"),
        Separator.SPACE,
    ),
    RegularExpression.sequence(
        Separator.LINE_BREAK,
        Separator.SPACE_OR_TAB.zero_or_more(),
        Separator.LINE_BREAK,
    ),
).compiled()
"""
What stands between two sentences, items of a list or paragraphs.
"""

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
    WRITTEN_YEAR.captured_as(group=SentenceGroup.YEAR),
    "-",
    ONE_OR_TWO_DIGITS.captured_as(group=SentenceGroup.MONTH),
    "-",
    ONE_OR_TWO_DIGITS.captured_as(group=SentenceGroup.DAY),
    Anchor.WORD_BOUNDARY,
).compiled()
"""
A day such as ``2030-01-24``.
"""

NAMED_DAY = RegularExpression.sequence(
    Anchor.WORD_BOUNDARY,
    ONE_OR_TWO_DIGITS.captured_as(group=SentenceGroup.DAY),
    Separator.SPACE,
    RegularExpression.either(
        *MonthName, *(month.abbreviation for month in MonthName)
    ).captured_as(group=SentenceGroup.MONTH),
    Anchor.WORD_BOUNDARY,
    RegularExpression.sequence(
        Separator.SPACE, WRITTEN_YEAR.captured_as(group=SentenceGroup.YEAR)
    ).optional(),
).compiled()
"""
A day such as ``24 January``, with or without its year.
"""

DEADLINE_WORD = RegularExpression.sequence(
    Anchor.WORD_BOUNDARY,
    RegularExpression.either(*DeadlineCue).case_insensitive(),
    Anchor.WORD_BOUNDARY,
).compiled()
"""
A word that makes a sentence's day a deadline.
"""

EVENT_WORD = RegularExpression.sequence(
    Anchor.WORD_BOUNDARY,
    RegularExpression.either(*EventCue).case_insensitive(),
    Anchor.WORD_BOUNDARY,
).compiled()
"""
A word that makes a sentence's day one something takes place on.
"""

PULL_REQUEST_NUMBER = RegularExpression.sequence(
    "#",
    CharacterRange.ASCII_DIGIT.one_or_more().captured_as(group=SentenceGroup.NUMBER),
).compiled()
"""
A pull request of the same repository, such as ``#12``.
"""

# %% one sentence


@dataclass(frozen=True, kw_only=True)
class WorkSentence:
    """
    One sentence of an item's title or notes.
    """

    text: str
    """
    The sentence on one line.
    """

    first_written: date
    """
    The day it was first in any plan.
    """

    @staticmethod
    def split(*, text: str) -> Iterator[str]:
        """
        :param text: A title or notes.
        :return: Each sentence on one line, however the text wraps it.
        """
        for part in SENTENCE_BREAK.split(text):
            if sentence := " ".join(part.split()):
                yield sentence

    # %% what replaced what

    @property
    def names_replacement(self) -> bool:
        """
        Whether it opens with what replaced the work; further in, it names what replaced
        something else as often.
        """
        return self.text.casefold().startswith(ReplacementCue.REPLACED)

    @property
    def replaced_pull_request_numbers(self) -> tuple[int, ...]:
        """
        The pull requests it says the work replaces, by number.
        """
        _, _, replaced = self.text.casefold().partition(ReplacementCue.REPLACES)
        return tuple(
            int(found[SentenceGroup.NUMBER])
            for found in PULL_REQUEST_NUMBER.finditer(replaced)
        )

    # %% the days it names

    def dates(self) -> Iterator[ObservedDate]:
        """
        :return: Each day it names with a meaning, but those before it was written.
        """
        for pattern in (NUMBERED_DAY, NAMED_DAY):
            for found in pattern.finditer(self.text):
                day = self._day_of(found=found)
                meaning = self._meaning_of(found=found)
                if day is None or meaning is None or day < self.first_written:
                    continue
                yield ObservedDate(
                    day=day,
                    meaning=meaning,
                    text=self.text,
                    certainty=ObservationCertainty.LIKELY,
                )

    def _day_of(self, *, found: re.Match[str]) -> date | None:
        """
        :param found: A match of :data:`NUMBERED_DAY` or :data:`NAMED_DAY`.
        :return: The day, of the first year it can mean when it names none; ``None``
            for one no month has.
        """
        month_text = found[SentenceGroup.MONTH]
        month = (
            int(month_text)
            if month_text.isdecimal()
            else MonthName.number_of(text=month_text)
        )
        day = int(found[SentenceGroup.DAY])
        written = self.first_written
        is_next_year = (month, day) < (written.month, written.day)
        year = int(found[SentenceGroup.YEAR] or written.year + is_next_year)
        if not 1 <= month <= 12 or not 1 <= day <= monthrange(year, month)[1]:
            return None
        return date(year, month, day)

    def _meaning_of(self, *, found: re.Match[str]) -> DateMeaning | None:
        """
        :param found: Where the sentence names a day.
        :return: What happens on it, ``None`` when no word says.
        """
        if DEADLINE_WORD.search(self.text):
            return DateMeaning.DEADLINE
        if EVENT_WORD.search(self.text):
            return DateMeaning.EVENT
        words_before = self.text[: found.start()].casefold().split()
        if words_before and words_before[-1] in list(TargetCue):
            return DateMeaning.OWN_TARGET
        return None
