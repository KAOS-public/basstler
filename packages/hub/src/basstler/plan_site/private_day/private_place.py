"""
Where the owner's own day is read from and their answers to it are kept.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Self

from pydantic import AwareDatetime

from basstler.json_model import ValidatedJSONModel
from basstler.plan_site.locations import PrivateFolderLocation
from basstler.plan_site.private_day.folder_lock import FolderLock
from basstler.plan_site.private_day.private_day import PrivateDay
from basstler.recommender.exceptions import PrivateFolderMissing
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.page_documents import HasAnswerTimes, QuestionDocument
from basstler.recommender.page_export import PageExport
from basstler.text_file import TextFile

# %% what a page needs of it


class PrivateDayPlace(ABC):
    """
    Holds the owner's own day and what they answered to it.
    """

    @abstractmethod
    def read_day(self) -> PrivateDay | None:
        """
        :return: The day last made, ``None`` before the first and when only a release
            with another shape of it made one.
        """

    @abstractmethod
    def read_replaced_day(self) -> ReplacedDay | None:
        """
        :return: The day of an earlier date that the day took the place of, ``None``
            when that cannot be known.
        """

    @abstractmethod
    def read_answer[Document: HasAnswerTimes](
        self, *, path: PageDocumentPath, kind: type[Document]
    ) -> Document | None:
        """
        :param path: The document of an answer.
        :param kind: What it holds.
        :return: The answer, one taken back included, ``None`` when it was never given.
        """

    @abstractmethod
    def keep_answer(self, *, path: PageDocumentPath, answer: HasAnswerTimes) -> None:
        """
        Store an answer in place of what its document held.

        :param path: The answer's document.
        :param answer: The answer.
        """


# %% the day's file


class WrittenDay(ValidatedJSONModel):
    """
    A day as its file holds it, beside the shape it was written in.
    """

    day_shape_digest: str | None = None
    """
    That shape, ``None`` in a file older than this field.
    """

    day_content: dict[str, Any] = field(default_factory=dict)
    """
    The day, which only a release of the same shape can read.
    """

    @classmethod
    def from_day(cls, *, day: PrivateDay) -> Self:
        """
        :param day: A day.
        :return: What its file is to hold.
        """
        return cls(day_shape_digest=PrivateDay.shape_digest, day_content=day.to_json())

    @property
    def day(self) -> PrivateDay | None:
        """
        The day, ``None`` when it was written in another shape.
        """
        if self.day_shape_digest != PrivateDay.shape_digest:
            return None
        return PrivateDay.from_json(data=self.day_content)


@dataclass(frozen=True, kw_only=True)
class ReplacedDay:
    """
    A day after one of a later date took its place.
    """

    day: PrivateDay
    """
    The day.
    """

    collected_at: datetime
    """
    When its answers were collected for the later one, which knows none given after.
    """


class WrittenReplacedDay(ValidatedJSONModel):
    """
    A replaced day as its file holds it.
    """

    written_day: WrittenDay
    """
    The day.
    """

    collected_at: AwareDatetime
    """
    :attr:`ReplacedDay.collected_at`.
    """

    replaced_by: date
    """
    The date of the day that took its place.
    """


# %% a folder


@dataclass(frozen=True, kw_only=True)
class PrivateDayFolder(PrivateDayPlace):
    """
    The owner's private folder as that place, which a morning writes the day into.
    """

    private_folder: Path
    """
    The folder with the owner's private inputs.
    """

    @property
    def documents_folder(self) -> Path:
        """
        The folder of the questions asked and the answers given, laid out as a copy of
        the page's documents is.
        """
        return self.private_folder / PrivateFolderLocation.PAGE_DOCUMENTS

    @property
    def list_file(self) -> Path:
        """
        The day's list the day is made from.
        """
        return self.private_folder / PrivateFolderLocation.DAILY_LIST

    def read_day(self) -> PrivateDay | None:
        written = self.read_content(
            file=self.private_folder / PrivateFolderLocation.DAY, kind=WrittenDay
        )
        return None if written is None else written.day

    def read_replaced_day(self) -> ReplacedDay | None:
        written = self.read_content(
            file=self.private_folder / PrivateFolderLocation.REPLACED_DAY,
            kind=WrittenReplacedDay,
        )
        shown = self.read_day()
        if written is None or shown is None or written.replaced_by != shown.day:
            return None
        if (day := written.written_day.day) is None:
            return None
        return ReplacedDay(day=day, collected_at=written.collected_at)

    def read_answer[Document: HasAnswerTimes](
        self, *, path: PageDocumentPath, kind: type[Document]
    ) -> Document | None:
        return self.read_content(file=self.documents_folder / path.file, kind=kind)

    def keep_answer(self, *, path: PageDocumentPath, answer: HasAnswerTimes) -> None:
        self.write_content(file=self.documents_folder / path.file, content=answer)

    def read_documents(self) -> PageExport:
        """
        :raises PrivateFolderMissing: If there is no private folder.
        :raises PageExportUnreadable: If one was not written to its end.
        :return: The questions and answers so far, only a part of all the owner gave.
        """
        if not self.private_folder.is_dir():
            raise PrivateFolderMissing(folder=self.private_folder)
        self.documents_folder.mkdir(parents=True, exist_ok=True)
        return PageExport.read_from(folder=self.documents_folder, is_whole=False)

    def write_question(
        self, *, path: PageDocumentPath, question: QuestionDocument
    ) -> None:
        """
        :param path: A question's document.
        :param question: The question, as the day asks it.
        """
        self.write_content(file=self.documents_folder / path.file, content=question)

    def write_questions_of(self, *, documents: PageExport) -> None:
        """
        :param documents: Documents, each question among which is written here too.
        """
        questions = documents.every_document_in(
            collection=PageCollection.QUESTIONS, kind=QuestionDocument
        )
        for path, question in questions.items():
            self.write_question(path=path, question=question)

    def write_day(self, *, day: PrivateDay) -> None:
        """
        :param day: The day to show from now on.
        """
        self.write_content(
            file=self.private_folder / PrivateFolderLocation.DAY,
            content=WrittenDay.from_day(day=day),
        )

    def write_replaced_day(self, *, replaced: ReplacedDay, replaced_by: date) -> None:
        """
        :param replaced: The day shown until now.
        :param replaced_by: The date of the day about to take its place.
        """
        self.write_content(
            file=self.private_folder / PrivateFolderLocation.REPLACED_DAY,
            content=WrittenReplacedDay(
                written_day=WrittenDay.from_day(day=replaced.day),
                collected_at=replaced.collected_at,
                replaced_by=replaced_by,
            ),
        )

    def changing(self) -> AbstractContextManager[None]:
        """
        :return: What lets nobody else, this program or another, put a day in place of
            the one shown until its block ends.
        """
        return FolderLock(
            file=self.private_folder / PrivateFolderLocation.DAY_LOCK
        ).held()

    @staticmethod
    def read_content[Content: ValidatedJSONModel](
        *, file: Path, kind: type[Content]
    ) -> Content | None:
        """
        :param file: A file.
        :param kind: What it holds.
        :raises pydantic.ValidationError: If it holds something else.
        :return: That, ``None`` when there is no such file.
        """
        if not file.exists():
            return None
        return kind.from_json(data=json.loads(TextFile(path=file).read()))

    @staticmethod
    def write_content(*, file: Path, content: ValidatedJSONModel) -> None:
        """
        :param file: The file to write whole.
        :param content: What it is to hold.
        """
        file.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(content.to_json(), indent=2, ensure_ascii=False)
        TextFile(path=file).write_whole(text=f"{text}\n")
