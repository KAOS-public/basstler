"""
What an orchestrator was shown of the user's answers, which it confirmed as handled, and
which boards are its own.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Annotated

from pydantic import Field, Json, TypeAdapter

from basstler.environment import UserDirectoryVariable
from basstler.orchestration.locations import OrchestrationStateLocation
from basstler.orchestration.standing.answers.boards import BoardAnswer
from basstler.orchestration.standing.answers.documents import AnswerVersion
from basstler.orchestration.standing.exceptions import AnswerNotShown
from basstler.orchestration.standing.outside_text import OutsideJSONModel
from basstler.text_file import TextFile

# %% the memory


class AnswerMemory(OutsideJSONModel):
    """
    Which answers an orchestrator was shown and which it confirmed as handled.
    """

    shown: frozenset[AnswerVersion] = frozenset()
    """
    Every version printed.
    """

    handled: frozenset[AnswerVersion] = frozenset()
    """
    Every version confirmed as handled.
    """

    watched_boards: frozenset[str] = frozenset()
    """
    The boards the orchestrator named as its own, empty when it named none.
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
        return replace(self, shown=self.shown | {answer.version for answer in answers})

    def with_handled(self, *, board: str, reference: str) -> AnswerMemory:
        """
        :param board: A board.
        :param reference: The :attr:`AnswerVersion.reference` of an answer acted on.
        :return: The memory after that version was confirmed.
        :raises AnswerNotShown: If no such version was ever printed.
        """
        confirmed = {
            version
            for version in self.shown
            if version.board == board and version.reference == reference
        }
        if not confirmed:
            raise AnswerNotShown(board=board, reference=reference)
        return replace(self, handled=self.handled | confirmed)


# %% the file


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

    @property
    def stored(self) -> AnswerMemory | None:
        """
        What the file holds, ``None`` when it is missing or damaged.
        """
        if not self.path.is_file():
            return None
        parsed = TypeAdapter(
            Annotated[Json | str, Field(union_mode="left_to_right")]
        ).validate_python(TextFile(path=self.path).read_damaged())
        return AnswerMemory.read_or_none(data=parsed)

    @property
    def is_damaged(self) -> bool:
        """
        Whether there is a file that holds no memory.
        """
        return self.path.is_file() and self.stored is None

    def read(self) -> AnswerMemory:
        """
        :return: The memory, empty while nothing readable is stored.
        """
        return self.stored or AnswerMemory()

    def write(self, *, memory: AnswerMemory) -> None:
        """
        :param memory: The memory to keep.
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)
        TextFile(path=self.path).write(text=json.dumps(memory.to_json(), indent=2))
