"""
What an orchestrator knows of the answers on each board it read.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from functools import cached_property
from typing import Self

from basstler.orchestration.standing.answers.documents import (
    AnswerDocument,
    AnswerPage,
    AnswerVersion,
)
from basstler.orchestration.standing.outside_text import OutsideText
from basstler.orchestration.standing.paged_reading import PagedReading
from basstler.orchestration.standing.transcript import OrchestratorTranscript
from basstler.session_tool import ArtifactTool


@dataclass(frozen=True, kw_only=True)
class BoardAnswer:
    """
    An answer of the user as it was last read.
    """

    version: AnswerVersion
    """
    Which version of which answer it is.
    """

    document: AnswerDocument
    """
    The answer.
    """

    shown_before: bool = False
    """
    Whether this version was printed before.
    """

    @property
    def item_identifier(self) -> str:
        """
        The board's item answered.
        """
        return self.version.item_identifier

    @property
    def is_known_form(self) -> bool:
        """
        Whether the answer is an option with or without a note.
        """
        return self.document.content is not None

    @property
    def printed_option(self) -> str:
        """
        The whole option chosen, or the whole answer when it has another form.
        """
        content = self.document.content
        if content is None:
            return OutsideText(self.document.raw_text).single_line
        return OutsideText(content.option).quoted

    @property
    def printed_note(self) -> str:
        """
        The whole note, empty when there is none.
        """
        content = self.document.content
        return OutsideText(content.note).quoted if content and content.note else ""


@dataclass(frozen=True)
class BoardAnswers:
    """
    Every reading of the answers on one board.
    """

    board: str
    """
    The board.
    """

    readings: tuple[PagedReading[AnswerPage], ...]
    """
    The readings, oldest first, empty when it was never read.
    """

    @classmethod
    def of_transcript(cls, *, transcript: OrchestratorTranscript) -> list[Self]:
        """
        :param transcript: What an orchestrator called.
        :return: What it read of each board.
        """
        pages: dict[str, list[AnswerPage]] = {}
        for call in transcript.calls_of(tool=ArtifactTool.LIST_DOCUMENTS):
            page = AnswerPage.from_call(call=call)
            if page:
                pages.setdefault(page.board, []).append(page)
        return [
            cls(board=board, readings=tuple(PagedReading.split(pages=read)))
            for board, read in pages.items()
        ]

    @property
    def newest(self) -> PagedReading[AnswerPage] | None:
        """
        The last reading, ``None`` when it was never read.
        """
        return self.readings[-1] if self.readings else None

    @property
    def read_at(self) -> datetime | None:
        """
        When its answers were last read, ``None`` when they never were.
        """
        return self.newest and self.newest.begun_at

    @property
    def is_complete(self) -> bool:
        """
        Whether the last reading holds every answer.
        """
        return self.newest is not None and self.newest.is_complete

    @property
    def lacks_pages(self) -> bool:
        """
        Whether the last reading stopped before the last page.
        """
        return self.newest is not None and self.newest.missing_page_key is not None

    @property
    def missing_answer_count(self) -> int:
        """
        How many answers the last reading counted but did not show.
        """
        pages = self.newest.connected_pages if self.newest else ()
        return sum(page.missing_answer_count for page in pages)

    @cached_property
    def answers(self) -> tuple[BoardAnswer, ...]:
        """
        The answers last known: those a reading left out stay known until a complete one
        shows they are gone.
        """
        documents: dict[str, AnswerDocument] = {}
        for reading in self.readings:
            if reading.is_complete:
                documents = {}
            documents |= {
                document.item_identifier: document
                for page in (
                    reading.connected_pages if reading.is_complete else reading.pages
                )
                for document in page.documents
            }
        return tuple(
            BoardAnswer(
                version=document.version_on(board=self.board), document=document
            )
            for document in documents.values()
        )
