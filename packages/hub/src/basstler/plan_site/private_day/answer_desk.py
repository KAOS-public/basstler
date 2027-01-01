"""
Taking the owner's answers to their own day.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from enum import StrEnum
from itertools import chain, count
from typing import Annotated

from pydantic import Field

from basstler.json_model import ValidatedJSONModel
from basstler.plan_site.private_day.offered_answers import GivenAnswer, OfferedAnswer
from basstler.plan_site.private_day.private_day import PrivateDay
from basstler.plan_site.private_day.private_place import PrivateDayPlace
from basstler.recommender.page_documents import HasAnswerTimes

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

    work: str | None = None
    """
    The work of the task it is about, as a private file names it, which only an answer
    to the replaced day needs: the day's own buttons do not name that answer.
    """


# %% taking answers


@dataclass(frozen=True, kw_only=True)
class AnswerDesk:
    """
    Stores the answers that the day and the one it replaced offer, and no other.
    """

    place: PrivateDayPlace
    """
    What holds the day and keeps the answers.
    """

    clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    """
    Tells the current time.
    """

    lock: threading.Lock = field(
        default_factory=threading.Lock, init=False, compare=False, repr=False
    )
    """
    Held while an answer is taken, so that two at once do not mix.
    """

    @property
    def standing_answers(self) -> tuple[StandingAnswer, ...]:
        """
        Each answer to the day that holds, after those to the day it replaced that came
        too late to be collected for it.
        """
        replaced = self.place.read_replaced_day()
        late = (
            ()
            if replaced is None
            else (
                StandingAnswer(
                    answer=offered.identifier,
                    line=offered.line_of(document=document),
                    work=replaced.day.work_answered_by(answer=offered),
                )
                for offered, document in self._standing_answers_to(day=replaced.day)
                if document.last_change > replaced.collected_at
            )
        )
        day = self.place.read_day()
        given = () if day is None else self._standing_answers_to(day=day)
        return (
            *late,
            *(
                StandingAnswer(
                    answer=offered.identifier, line=offered.line_of(document=document)
                )
                for offered, document in given
            ),
        )

    def _standing_answers_to(
        self, *, day: PrivateDay
    ) -> Iterator[tuple[OfferedAnswer, HasAnswerTimes]]:
        """
        :param day: A day.
        :return: Each answer to it that holds, with what it is stored as.
        """
        for offered in chain.from_iterable(self._groups_of(day=day)):
            document = self._standing_document(offered=offered)
            if document is not None:
                yield offered, document

    @property
    def answered_groups(self) -> tuple[tuple[OfferedAnswer, ...], ...]:
        """
        The answers the day offers about each thing one of them was given to.
        """
        day = self.place.read_day()
        return tuple(
            group
            for group in (() if day is None else day.answer_groups)
            if any(
                self._standing_document(offered=offered) is not None
                for offered in group
            )
        )

    def take(self, *, posted: PostedAnswer) -> str | None:
        """
        :param posted: A press of a button.
        :return: The line to show once the answer is stored, ``None`` when no day
            offers it, it lacks something or is not there to take back.
        """
        with self.lock:
            found = next(
                (
                    (offered, group)
                    for group in self._answer_groups()
                    for offered in group
                    if offered.identifier == posted.answer
                ),
                None,
            )
            if found is None:
                return None
            offered, group = found
            if posted.undone:
                is_taken_back = self._take_back(offered=offered)
                return offered.confirmation if is_taken_back else None
            kept = self._keep(offered=offered, posted=posted, group=group)
            return None if kept is None else offered.line_of(document=kept)

    def _take_back(self, *, offered: OfferedAnswer) -> bool:
        """
        Store that an answer was taken back.

        :param offered: The answer.
        :return: Whether it was the one that held.
        """
        standing = self._standing_document(offered=offered)
        if standing is None:
            return False
        self.place.keep_answer(
            path=offered.path,
            answer=replace(standing, undone=True, changed_at=self.clock()),
        )
        return True

    def _keep(
        self,
        *,
        offered: OfferedAnswer,
        posted: PostedAnswer,
        group: tuple[OfferedAnswer, ...],
    ) -> HasAnswerTimes | None:
        """
        Store an answer in place of every other one about the same thing.

        :param offered: The answer.
        :param posted: What was given with it.
        :param group: Every answer about that.
        :return: What is stored, ``None`` when it needs more than was given.
        """
        now = self.clock()
        earlier = self.place.read_answer(path=offered.path, kind=offered.document_kind)
        given = GivenAnswer(
            given_on=now.astimezone().date(),
            at=now if earlier is None else earlier.at,
            changed_at=None if earlier is None else now,
            sentence=posted.sentence,
            day=posted.day if isinstance(posted.day, date) else None,
        )
        if not offered.is_complete_with(given=given):
            return None
        document = offered.document_of(given=given)
        self.place.keep_answer(path=offered.path, answer=document)
        for other in group:
            if other.path != offered.path:
                self._take_back(offered=other)
        return document

    def _standing_document(self, *, offered: OfferedAnswer) -> HasAnswerTimes | None:
        """
        :param offered: An answer of the day.
        :return: What it is stored as, ``None`` when it does not hold.
        """
        stored = self.place.read_answer(path=offered.path, kind=offered.document_kind)
        if stored is None or stored.undone or not offered.is_given_by(document=stored):
            return None
        return stored

    def _answer_groups(self) -> Iterator[tuple[OfferedAnswer, ...]]:
        """
        :return: The answers of the day and of the one it replaced, those about one
            thing together; none before the first day.
        """
        day = self.place.read_day()
        if day is not None:
            yield from self._groups_of(day=day)
        replaced = self.place.read_replaced_day()
        if replaced is not None:
            yield from self._groups_of(day=replaced.day)

    def _groups_of(self, *, day: PrivateDay) -> Iterator[tuple[OfferedAnswer, ...]]:
        """
        :param day: A day.
        :return: Its answers, then each remark it was given and the next one it takes.
        """
        yield from day.answer_groups
        if day.list_reasons is None:
            return
        for number in count(1):
            remark = day.list_reasons.remark.numbered(number=number)
            yield (remark,)
            if not self.place.read_answer(path=remark.path, kind=remark.document_kind):
                return
