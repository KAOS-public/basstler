"""
What the sentences of a plan item say that no field of a plan holds: the days it names,
and the work that replaced it.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from basstler.recommender.observations import (
    DateMeaning,
    ObservationCertainty,
    ObservedDate,
)
from basstler.recommender.written_day import WrittenDay
from basstler.regular_expression import (
    Anchor,
    CharacterRange,
    CharacterSet,
    RegularExpression,
    Separator,
)

# %% the words looked for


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
        for written in WrittenDay.every_in(
            text=self.text, written_on=self.first_written
        ):
            meaning = self._meaning_of(written=written)
            if meaning is None or written.day < self.first_written:
                continue
            yield ObservedDate(
                day=written.day,
                meaning=meaning,
                text=self.text,
                certainty=ObservationCertainty.LIKELY,
            )

    def _meaning_of(self, *, written: WrittenDay) -> DateMeaning | None:
        """
        :param written: Where the sentence names a day.
        :return: What happens on it, ``None`` when no word says.
        """
        if DEADLINE_WORD.search(self.text):
            return DateMeaning.DEADLINE
        if EVENT_WORD.search(self.text):
            return DateMeaning.EVENT
        words_before = self.text[: written.start].casefold().split()
        if words_before and words_before[-1] in list(TargetCue):
            return DateMeaning.OWN_TARGET
        return None
