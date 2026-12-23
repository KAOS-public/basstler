"""
The user's answers on the boards an orchestrator read, and which of them it was shown
and has confirmed as handled.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Annotated

from pydantic import Field

from basstler.environment import UserDirectoryVariable
from basstler.json_model import ValidatedJSONModel
from basstler.orchestration.locations import OrchestrationStateLocation
from basstler.orchestration.standing.exceptions import AnswerNotShown
from basstler.text_file import TextFile

ANSWERS_COLLECTION = "answers"
"""
The collection of a board's database the user's answers are kept in.
"""

# %% what the tool answers


class AnswerData(ValidatedJSONModel):
    """
    What the user answered.
    """

    option: str = ""
    """
    The option chosen.
    """

    note: str = ""
    """
    What the user added.
    """


class AnswerDocument(ValidatedJSONModel):
    """
    One answer as the board's database holds it.
    """

    item_identifier: Annotated[str, Field(alias="id")]
    """
    The board's item answered.
    """

    version: int
    """
    How often the answer was written.
    """

    data: AnswerData = AnswerData()
    """
    The answer, empty when it was too large to list.
    """


class DocumentListSummary(ValidatedJSONModel):
    """
    What precedes the documents of a page.
    """

    next_cursor: Annotated[str | None, Field(alias="nextCursor")] = None
    """
    What the next page is asked for by, empty or ``None`` on the last one.
    """


class DocumentListArguments(ValidatedJSONModel):
    """
    What the documents were asked for by.
    """

    board: Annotated[str, Field(alias="slug")]
    """
    The board's artifact.
    """

    collection: str
    """
    The collection read.
    """

    cursor: str | None = None
    """
    The page asked for, ``None`` for the first.
    """


# %% an answer and what became of it


class AnswerVersion(ValidatedJSONModel):
    """
    One version of an answer of the user.
    """

    board: str
    """
    The board it was given on.
    """

    item_identifier: str
    """
    The board's item answered.
    """

    version: int
    """
    How often the answer had been written.
    """


@dataclass(frozen=True, kw_only=True)
class BoardAnswer:
    """
    An answer of the user as it was last read.
    """

    version: AnswerVersion
    """
    Which version of which answer it is.
    """

    content: AnswerData
    """
    What the user answered.
    """

    read_at: datetime
    """
    When it was read.
    """

    shown_before: bool = False
    """
    Whether this version was printed before.
    """

    @property
    def board(self) -> str:
        """
        The board it was given on.
        """
        return self.version.board

    @property
    def item_identifier(self) -> str:
        """
        The board's item answered.
        """
        return self.version.item_identifier


@dataclass(frozen=True, kw_only=True)
class BoardReading:
    """
    One reading of a board's answers, over all the pages it took.
    """

    board: str
    """
    The board read.
    """

    read_at: datetime
    """
    When its first page was read.
    """

    is_complete: bool
    """
    Whether every page was read.
    """

    answers: tuple[BoardAnswer, ...]
    """
    The answers it holds, those of an earlier reading included while pages are missing.
    """


class AnswerMemory(ValidatedJSONModel):
    """
    Which answers the orchestrator was shown and which it confirmed as handled.
    """

    shown: frozenset[AnswerVersion] = frozenset()
    """
    The newest version printed of each answer.
    """

    handled: frozenset[AnswerVersion] = frozenset()
    """
    Every version confirmed as handled.
    """

    def unhandled(self, *, answers: Iterable[BoardAnswer]) -> tuple[BoardAnswer, ...]:
        """
        :param answers: The answers the boards hold.
        :return: Those whose version nobody confirmed, each saying whether it was shown.
        """
        return tuple(
            replace(answer, shown_before=answer.version in self.shown)
            for answer in answers
            if answer.version not in self.handled
        )

    def with_shown(self, *, answers: Iterable[BoardAnswer]) -> AnswerMemory:
        """
        :param answers: The answers printed now.
        :return: The memory after they were printed.
        """
        printed = {
            (answer.board, answer.item_identifier): answer.version for answer in answers
        }
        kept = {
            (version.board, version.item_identifier): version for version in self.shown
        }
        return replace(self, shown=frozenset({**kept, **printed}.values()))

    def with_handled(self, *, board: str, item_identifier: str) -> AnswerMemory:
        """
        :param board: A board.
        :param item_identifier: An item on it whose answer was acted on.
        :return: The memory after the version printed last was confirmed.
        :raises AnswerNotShown: If no answer to the item was ever printed.
        """
        confirmed = {
            version
            for version in self.shown
            if (version.board, version.item_identifier) == (board, item_identifier)
        }
        if not confirmed:
            raise AnswerNotShown(board=board, item_identifier=item_identifier)
        return replace(self, handled=self.handled | confirmed)


@dataclass(frozen=True, kw_only=True)
class AnswerMemoryFile:
    """
    The file an orchestrator's memory of answers is kept in between two commands.
    """

    path: Path
    """
    Where it is.
    """

    @classmethod
    def of_session(cls, *, session_identifier: str) -> AnswerMemoryFile:
        """
        :param session_identifier: The orchestrator session's identifier.
        :return: The file its memory is kept in.
        """
        data_directory = UserDirectoryVariable.DATA_HOME.directory(
            environment=os.environ
        )
        return cls(
            path=data_directory
            / OrchestrationStateLocation.ANSWER_MEMORIES
            / f"{session_identifier}.json"
        )

    def read(self) -> AnswerMemory:
        """
        :return: The memory, empty before anything was shown.
        """
        if not self.path.is_file():
            return AnswerMemory()
        return AnswerMemory.from_json(data=json.loads(TextFile(path=self.path).read()))

    def write(self, *, memory: AnswerMemory) -> None:
        """
        :param memory: The memory to keep.
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)
        TextFile(path=self.path).write(text=json.dumps(memory.to_json(), indent=2))
