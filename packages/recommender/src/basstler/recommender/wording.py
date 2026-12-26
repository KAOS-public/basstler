"""
How a list's findings and reasons word what they count and when work is due.
"""

from __future__ import annotations

from calendar import month_name
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, kw_only=True)
class CountedNoun:
    """
    So many of one thing.
    """

    count: float
    """
    How many there are.
    """

    singular: str
    """
    The word for one of them, whose plural ends in ``s``.
    """

    @property
    def text(self) -> str:
        """
        Such as ``1 day`` or ``3 days``.
        """
        return f"{self.count:g} {self.singular}{'' if self.count == 1 else 's'}"


@dataclass(frozen=True, kw_only=True)
class BeginningOfText:
    """
    As much of a text as there is room for, cut between two words.
    """

    words: str
    """
    The text.
    """

    most_words: int
    """
    How many of its words are kept.
    """

    @property
    def text(self) -> str:
        """
        Them, with an ellipsis where the text goes on.
        """
        words = self.words.split()
        goes_on = "\u2026" if len(words) > self.most_words else ""
        return f"{' '.join(words[: self.most_words])}{goes_on}"


@dataclass(frozen=True, kw_only=True)
class SentenceStart:
    """
    Words that begin a sentence.
    """

    words: str
    """
    The words, at least one.
    """

    @property
    def text(self) -> str:
        """
        Them with a capital first letter, the others as they are.
        """
        return f"{self.words[0].upper()}{self.words[1:]}"


@dataclass(frozen=True, kw_only=True)
class FullSentence:
    """
    Words that stand as a sentence of their own.
    """

    words: str
    """
    The words, at least one.
    """

    @property
    def text(self) -> str:
        """
        Them with a full stop, unless they end in a mark of their own.
        """
        full_stop = "" if self.words.endswith((".", "?", "!")) else "."
        return f"{self.words}{full_stop}"


@dataclass(frozen=True, kw_only=True)
class QuotedWords:
    """
    The beginning of a longer text, in quotation marks.
    """

    words: str
    """
    The text.
    """

    most_words: int = 12
    """
    How many of its words are quoted.
    """

    @property
    def text(self) -> str:
        """
        Them, with an ellipsis where the text goes on.
        """
        quoted = BeginningOfText(words=self.words, most_words=self.most_words)
        return f"\u201c{quoted.text}\u201d"


@dataclass(frozen=True, kw_only=True)
class RoughWait:
    """
    How long somebody waits, no more exact than a person says it.
    """

    days: int
    """
    How many days.
    """

    @property
    def text(self) -> str:
        """
        Such as ``3 days``, or ``about a week`` for seven days and one more or less.
        """
        if abs(self.days - 7) <= 1:
            return "about a week"
        return CountedNoun(count=self.days, singular="day").text


@dataclass(frozen=True, kw_only=True)
class FullDay:
    """
    A day named with its year.
    """

    day: date
    """
    The day.
    """

    @property
    def text(self) -> str:
        """
        Such as ``24 January 2030``.
        """
        return f"{self.day.day} {self.day:%B %Y}"


@dataclass(frozen=True, kw_only=True)
class PlainDay:
    """
    A day as a reader names it.
    """

    named_day: date
    """
    The day.
    """

    day: date
    """
    The day it is named on.
    """

    @property
    def text(self) -> str:
        """
        Such as ``24 January``, with its year when that is another one.
        """
        text = f"{self.named_day.day} {month_name[self.named_day.month]}"
        if self.named_day.year == self.day.year:
            return text
        return f"{text} {self.named_day.year}"


@dataclass(frozen=True, kw_only=True)
class DueDay:
    """
    A deadline as seen from one day.
    """

    deadline: date
    """
    The last day the work is of use.
    """

    day: date
    """
    The day it is seen from.
    """

    @property
    def text(self) -> str:
        """
        Such as ``is due on 2030-01-24, in 1 day``.
        """
        if self.deadline == self.day:
            return f"is due on {self.deadline}, today"
        return self._text_naming(day_text=self.deadline.isoformat())

    @property
    def plain_text(self) -> str:
        """
        Such as ``is due on 24 January, in 3 days``.
        """
        if self.deadline == self.day:
            return "is due today"
        return self._text_naming(
            day_text=PlainDay(named_day=self.deadline, day=self.day).text
        )

    def _text_naming(self, *, day_text: str) -> str:
        """
        :param day_text: The deadline, which is another day than :attr:`day`.
        :return: It and how far away it is.
        """
        days_left = (self.deadline - self.day).days
        distance = CountedNoun(count=abs(days_left), singular="day").text
        if days_left < 0:
            return f"was due on {day_text}, {distance} ago"
        return f"is due on {day_text}, in {distance}"
