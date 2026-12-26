"""
Taking the owner's answers to their own day.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Annotated

from pydantic import Field

from basstler.json_model import ValidatedJSONModel
from basstler.plan_site.private_day.offered_answers import GivenAnswer, OfferedAnswer
from basstler.plan_site.private_day.private_place import PrivateDayPlace

# %% what a page posts


class PostedAnswerField(StrEnum):
    """
    The fields a press of a button posts, besides the server's token.
    """

    ANSWER = "answer"
    SENTENCE = "sentence"
    DAY = "day"
    UNDONE = "undone"


class PostedAnswer(ValidatedJSONModel):
    """
    One press of a button, or of Undo after it.
    """

    answer: Annotated[str, Field(alias=PostedAnswerField.ANSWER)] = ""
    """
    The answer the button names, empty when it names none.
    """

    sentence: Annotated[str | None, Field(alias=PostedAnswerField.SENTENCE)] = None
    """
    What the owner wrote with it.
    """

    day: Annotated[
        date | str | None,
        Field(alias=PostedAnswerField.DAY, union_mode="left_to_right"),
    ] = None
    """
    The day they chose with it, a text when it is no day.
    """

    undone: Annotated[bool, Field(alias=PostedAnswerField.UNDONE)] = False
    """
    Whether they take the answer back.
    """


@dataclass(frozen=True, kw_only=True)
class StandingAnswer:
    """
    An answer to the day that holds.
    """

    answer: str
    """
    The answer, as its button names it.
    """

    line: str
    """
    The line in place of what was answered.
    """


# %% taking answers


@dataclass(frozen=True, kw_only=True)
class AnswerDesk:
    """
    Stores the answers a day offers, and no other.
    """

    place: PrivateDayPlace
    """
    What holds the day and keeps the answers.
    """

    clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    """
    Tells the current time.
    """

    @property
    def standing_answers(self) -> tuple[StandingAnswer, ...]:
        """
        Each answer to the day that holds.
        """
        return tuple(
            StandingAnswer(answer=offered.identifier, line=offered.confirmation)
            for offered in self._offered_answers()
            if (
                stored := self.place.read_answer(
                    path=offered.path, kind=offered.document_kind
                )
            )
            is not None
            and not stored.undone
            and offered.is_given_by(document=stored)
        )

    def take(self, *, posted: PostedAnswer) -> str | None:
        """
        :param posted: A press of a button.
        :return: The line to show once the answer is stored, ``None`` when the day does
            not offer it, it lacks something or there is nothing to take back.
        """
        offered = next(
            (
                offered
                for offered in self._offered_answers()
                if offered.identifier == posted.answer
            ),
            None,
        )
        if offered is None:
            return None
        now = self.clock()
        earlier = self.place.read_answer(path=offered.path, kind=offered.document_kind)
        if posted.undone:
            if earlier is None:
                return None
            answer = replace(earlier, undone=True, changed_at=now)
        else:
            given = GivenAnswer(
                given_on=now.astimezone().date(),
                at=now if earlier is None else earlier.at,
                changed_at=None if earlier is None else now,
                sentence=posted.sentence,
                day=posted.day if isinstance(posted.day, date) else None,
            )
            if not offered.is_complete_with(given=given):
                return None
            answer = offered.document_of(given=given)
        self.place.keep_answer(path=offered.path, answer=answer)
        return offered.confirmation

    def _offered_answers(self) -> Iterator[OfferedAnswer]:
        """
        :return: Every answer of the day, none before the first.
        """
        day = self.place.read_day()
        if day is not None:
            yield from day.offered_answers
