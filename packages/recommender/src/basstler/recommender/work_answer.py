"""
What a person answered about the work their day lists, as a log other programs write too
and from which nothing is ever deleted.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal, Self
from uuid import UUID, uuid4

from pydantic import (
    AwareDatetime,
    BeforeValidator,
    ConfigDict,
    Field,
    Json,
    StrictInt,
    TypeAdapter,
)

from basstler.json_model import ValidatedJSONModel
from basstler.recommender.exceptions import AnswerLogUnreadable
from basstler.recommender.listed_work import ListedWork
from basstler.recommender.work_name import NamedWork, WorkName, WorkReference

# %% one answer


class AnswerRecord(
    ValidatedJSONModel,
    config=ConfigDict(extra="forbid", use_attribute_docstrings=True),
):
    """
    A part of the log, refusing keys it does not read, so none is lost when the log is
    written again.
    """


class WorkAnswer(AnswerRecord, ABC):
    """
    One thing a person said about one piece of work, never changed once it was said.
    """

    answer_id: UUID
    """
    The answer's own identity, by which a later answer takes it back.
    """

    work: NamedWork
    """
    The work it is about: ``owner/repo:plan/item`` or, for an issue, ``owner/repo#12``.
    """

    answered_at: AwareDatetime
    """
    When it was given, with its zone.
    """


class TakenBack(WorkAnswer):
    """
    An earlier answer no longer holds.
    """

    taken_back_id: UUID
    """
    The :attr:`WorkAnswer.answer_id` of that answer.
    """

    kind: Literal["taken_back"] = "taken_back"
    """
    What kind of answer this is.
    """


# %% putting off


class PutOff(WorkAnswer, ABC):
    """
    The work is not to be listed for a while.
    """

    @abstractmethod
    def holds(self, *, now: datetime, listed: ListedWork) -> bool:
        """
        :param now: The moment of reading, with its zone.
        :param listed: What the ranking read knows.
        :return: Whether the work is still to be left out.
        """

    @property
    @abstractmethod
    def end(self) -> str:
        """
        Until when, as a person reads it after "until".
        """


class PutOffUntilDay(PutOff):
    """
    The work is back on a day.
    """

    back_at: AwareDatetime
    """
    The start of that day in the person's zone.
    """

    kind: Literal["put_off_until_day"] = "put_off_until_day"
    """
    What kind of answer this is.
    """

    def holds(self, *, now: datetime, listed: ListedWork) -> bool:
        return now < self.back_at

    @property
    def end(self) -> str:
        if self.back_at.time() == datetime.min.time():
            return f"{self.back_at:%Y-%m-%d}"
        return f"{self.back_at:%Y-%m-%d %H:%M %Z}"


class PutOffUntilOver(PutOff):
    """
    The work is back once other work is finished or gone.
    """

    awaited_work: NamedWork
    """
    That other work, named as :attr:`WorkAnswer.work` is.
    """

    kind: Literal["put_off_until_over"] = "put_off_until_over"
    """
    What kind of answer this is.
    """

    def holds(self, *, now: datetime, listed: ListedWork) -> bool:
        return not listed.is_over(work=self.awaited_work)

    @property
    def end(self) -> str:
        return f"{WorkName().write(owned=self.awaited_work)} is over"


# %% the log


class AnswerLog(AnswerRecord):
    """
    Every answer one person gave. A new kind of answer keeps :attr:`schema_version`; a
    field removed or changed raises it.
    """

    schema_version: Annotated[
        Literal[1], BeforeValidator(TypeAdapter(StrictInt).validate_python)
    ]
    """
    Which shape the log has.
    """

    answers: tuple[
        Annotated[
            PutOffUntilDay | PutOffUntilOver | TakenBack, Field(discriminator="kind")
        ],
        ...,
    ]
    """
    The answers, in the order they were added.
    """

    @classmethod
    def empty(cls) -> Self:
        """
        :return: The log of a person who gave no answer yet.
        """
        return cls(schema_version=1, answers=())

    @classmethod
    def from_file(cls, *, path: Path) -> Self:
        """
        :param path: A file holding a log.
        :return: The log.
        :raises AnswerLogUnreadable: If it holds none this release reads.
        """
        content = path.read_bytes()
        log_text = TypeAdapter(Json[cls])
        if not log_text.validator.isinstance_python(content):
            raise AnswerLogUnreadable(path=path)
        return log_text.validate_python(content)

    @classmethod
    def json_schema(cls) -> dict[str, Any]:
        """
        :return: The JSON schema of what :meth:`to_json` writes.
        """
        return TypeAdapter(cls).json_schema(mode="serialization")

    @property
    def put_offs_not_taken_back(self) -> tuple[PutOff, ...]:
        """
        Every answer that put work off and was not taken back, the latest given last.
        """
        taken_back = {
            answer.taken_back_id
            for answer in self.answers
            if isinstance(answer, TakenBack)
        }
        standing = (
            answer
            for answer in self.answers
            if isinstance(answer, PutOff) and answer.answer_id not in taken_back
        )
        return tuple(sorted(standing, key=lambda answer: answer.answered_at))

    @property
    def standing_put_offs(self) -> dict[WorkReference, PutOff]:
        """
        For each work put off, the latest answer of :attr:`put_offs_not_taken_back`,
        whether or not its end has come.
        """
        return {answer.work: answer for answer in self.put_offs_not_taken_back}

    def taking_back_put_offs_of(self, *, work: WorkReference) -> tuple[TakenBack, ...]:
        """
        :param work: Some work.
        :return: The new answers, given now, after which nothing puts it off any more.
        """
        now = datetime.now(UTC).astimezone()
        return tuple(
            TakenBack(
                answer_id=uuid4(),
                work=work,
                answered_at=now,
                taken_back_id=answer.answer_id,
            )
            for answer in self.put_offs_not_taken_back
            if answer.work == work
        )

    def put_offs_holding(
        self, *, now: datetime, listed: ListedWork
    ) -> dict[WorkReference, PutOff]:
        """
        :param now: The moment of reading, with its zone.
        :param listed: What the ranking read knows.
        :return: :attr:`standing_put_offs` whose end has not come.
        """
        return {
            work: answer
            for work, answer in self.standing_put_offs.items()
            if answer.holds(now=now, listed=listed)
        }
