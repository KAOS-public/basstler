"""
The answers of the user an orchestrator has not handled, and what it has to read to know
of them all.
"""

from __future__ import annotations

import shlex
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property

from basstler.class_property import classproperty
from basstler.orchestration.command_names import OrchestrationCommand
from basstler.orchestration.locations import OrchestrationLocation
from basstler.orchestration.standing.answers.boards import BoardAnswer, BoardAnswers
from basstler.orchestration.standing.answers.memory import AnswerMemory
from basstler.orchestration.standing.outside_text import UnreadablePart
from basstler.orchestration.standing.part import StandingPart
from basstler.session_tool import ArtifactTool


@dataclass(frozen=True, kw_only=True)
class AnswersReport(StandingPart):
    """
    The answers nobody confirmed as handled, board by board.
    """

    boards: tuple[BoardAnswers, ...]
    """
    Every board read.
    """

    memory: AnswerMemory
    """
    Which answers were shown and handled, and which boards are the orchestrator's.
    """

    memory_is_damaged: bool
    """
    Whether an earlier memory was lost because its file could not be read.
    """

    @classproperty
    def template(cls) -> str:
        return OrchestrationLocation.ANSWERS_TEMPLATE.name

    @cached_property
    def watched_boards(self) -> list[BoardAnswers]:
        """
        The boards the orchestrator named, read or not, or every board read when it
        named none.
        """
        named = self.memory.watched_boards
        read = {board.board: board for board in self.boards}
        return [
            read.get(name) or BoardAnswers(board=name, readings=())
            for name in sorted(named) or read
        ]

    @property
    def other_boards(self) -> list[BoardAnswers]:
        """
        The boards read that the orchestrator did not name.
        """
        return [board for board in self.boards if board not in self.watched_boards]

    def unhandled_on(self, *, board: BoardAnswers) -> tuple[BoardAnswer, ...]:
        """
        :param board: A board.
        :return: The answers on it nobody confirmed as handled.
        """
        return self.memory.unhandled(answers=board.answers)

    @property
    def new_answers(self) -> tuple[BoardAnswer, ...]:
        """
        The unhandled answers on the watched boards.
        """
        return tuple(
            answer
            for board in self.watched_boards
            for answer in self.unhandled_on(board=board)
        )

    def has_to_be_read(self, *, board: BoardAnswers) -> bool:
        """
        :param board: A board.
        :return: Whether its answers have to be read again, or to their last page.
        """
        return not (
            board.read_at
            and board.is_complete
            and self.is_current(read_at=board.read_at)
        )

    @property
    def unreadable_parts(self) -> Iterator[UnreadablePart]:
        """
        :attr:`StandingPart.unreadable_parts`: the memory, and the last readings of the
        watched boards.
        """
        if self.memory_is_damaged:
            yield UnreadablePart.ANSWER_MEMORY
        for board in self.watched_boards:
            if board.newest and board.newest.is_damaged:
                yield UnreadablePart.ANSWERS

    @staticmethod
    def command_line(command: OrchestrationCommand, *arguments: str) -> str:
        """
        :param command: A command.
        :param arguments: Its arguments.
        :return: What is typed to run it.
        """
        return f"basstler {command.group} {command} {shlex.join(arguments)}"

    @staticmethod
    def quoted_argument(*, text: str) -> str:
        """
        :param text: What is copied into a command.
        :return: It as one argument of a shell command, whatever it holds.
        """
        return shlex.quote(text)

    @property
    def text(self) -> str:
        """
        :attr:`StandingPart.text`.
        """
        return self.render_template(
            part=self,
            OrchestrationCommand=OrchestrationCommand,
            LIST_DOCUMENTS=ArtifactTool.LIST_DOCUMENTS,
            GET_DOCUMENT=ArtifactTool.GET_DOCUMENT,
        ).strip()
