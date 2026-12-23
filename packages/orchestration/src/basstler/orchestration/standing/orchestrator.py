"""
An orchestrator session: what it read of its sessions and boards, and its memory of the
answers it handled.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from functools import cached_property

from basstler.orchestration.standing.board_answers import (
    ANSWERS_COLLECTION,
    AnswerDocument,
    AnswerMemoryFile,
    AnswerVersion,
    BoardAnswer,
    BoardReading,
    DocumentListArguments,
    DocumentListSummary,
)
from basstler.orchestration.standing.judgement import (
    EventReading,
    ReadingLimits,
    SessionFacts,
)
from basstler.orchestration.standing.report import SessionListReading, StandingReport
from basstler.orchestration.standing.session_events import (
    SessionEventAnswer,
    SessionEventArguments,
)
from basstler.orchestration.standing.session_list import (
    SessionListAnswer,
    SessionListArguments,
    SessionRow,
    SessionStatus,
)
from basstler.orchestration.standing.tool_calls import OrchestratorTranscript
from basstler.session_tool import ArtifactTool, CloudSessionTool, SessionTool


@dataclass(frozen=True, kw_only=True)
class ListedSession:
    """
    A session with the time the list showing it was read.
    """

    row: SessionRow
    """
    The session as listed.
    """

    read_at: datetime
    """
    When the list was read.
    """


@dataclass(frozen=True)
class Orchestrator:
    """
    A Claude Code session that starts other sessions and reads the user's answers.
    """

    transcript: OrchestratorTranscript
    """
    What it called and was answered.
    """

    memory_file: AnswerMemoryFile = field(kw_only=True)
    """
    Which answers it was shown and handled.
    """

    limits: ReadingLimits = field(default=ReadingLimits(), kw_only=True)
    """
    How old a fact may be before it no longer counts.
    """

    @classmethod
    def running(cls) -> Orchestrator:
        """
        :return: The orchestrator whose session the program runs in.
        :raises OrchestratorTranscriptNotFound: If the session keeps no transcript.
        """
        transcript = OrchestratorTranscript.of_running_session()
        return cls(
            transcript=transcript,
            memory_file=AnswerMemoryFile.of_session(
                session_identifier=transcript.session_identifier
            ),
        )

    # %% what it does

    def standing(self, *, now: datetime) -> StandingReport:
        """
        :param now: When it is asked for.
        :return: Where its sessions stand and which answers it has not handled.
        """
        memory = self.memory_file.read()
        return StandingReport(
            now=now,
            limits=self.limits,
            session_list=self.session_list,
            sessions=tuple(facts.standing for facts in self.open_sessions(now=now)),
            sessions_started_since_list=self.sessions_started_since_list,
            boards=self.boards,
            new_answers=memory.unhandled(
                answers=(answer for board in self.boards for answer in board.answers)
            ),
        )

    def show_standing(self, *, now: datetime) -> StandingReport:
        """
        :meth:`standing`, remembering that its answers were shown.
        """
        report = self.standing(now=now)
        self.memory_file.write(
            memory=self.memory_file.read().with_shown(answers=report.new_answers)
        )
        return report

    def confirm_handled(self, *, board: str, item_identifiers: tuple[str, ...]) -> None:
        """
        Remember that answers were acted on.

        :param board: The board they were given on.
        :param item_identifiers: The board's items answered.
        :raises AnswerNotShown: If one of them was never printed; none is then
            remembered.
        """
        memory = self.memory_file.read()
        for item_identifier in item_identifiers:
            memory = memory.with_handled(board=board, item_identifier=item_identifier)
        self.memory_file.write(memory=memory)

    # %% the sessions it started

    @cached_property
    def session_list_readings(self) -> tuple[SessionListReading, ...]:
        """
        Every page read of the list of the sessions it started, oldest first.
        """
        return tuple(
            SessionListReading(
                arguments=SessionListArguments.from_json(data=call.use.arguments),
                page=SessionListAnswer.from_json(data=answer).page,
                read_at=call.answered_at,
            )
            for call in self.transcript.calls_of(tool=CloudSessionTool.LIST_SESSIONS)
            if SessionListArguments.from_json(data=call.use.arguments).children
            for answer in call.json_objects
        )

    @property
    def session_list(self) -> SessionListReading | None:
        """
        The last page read of the list, ``None`` when it was never read.
        """
        return self.session_list_readings[-1] if self.session_list_readings else None

    @property
    def sessions_started_since_list(self) -> int:
        """
        How many sessions it started after it last began to read the list.
        """
        began_at = [
            reading.read_at
            for reading in self.session_list_readings
            if reading.arguments.starts_reading
        ]
        return len(
            [
                call
                for call in self.transcript.calls_of(
                    tool=CloudSessionTool.CREATE_SESSION
                )
                if began_at and call.answered_at > began_at[-1]
            ]
        )

    def open_sessions(self, *, now: datetime) -> list[SessionFacts]:
        """
        :param now: When they are judged.
        :return: What is known of each session that is not archived.
        """
        listed = {
            row.identifier: ListedSession(row=row, read_at=reading.read_at)
            for reading in self.session_list_readings
            for row in reading.page.rows
        }
        archived_at = self.last_calls_by_session(tool=CloudSessionTool.ARCHIVE_SESSION)
        messaged_at = self.last_calls_by_session(tool=CloudSessionTool.MESSAGE_SESSION)
        return [
            SessionFacts(
                row=session.row,
                row_read_at=session.read_at,
                newest_events=self.newest_events.get(identifier),
                messaged_at=messaged_at.get(identifier),
                now=now,
                limits=self.limits,
            )
            for identifier, session in listed.items()
            if session.row.status is not SessionStatus.ARCHIVED
            and archived_at.get(identifier, session.read_at) <= session.read_at
        ]

    def last_calls_by_session(self, *, tool: SessionTool) -> dict[str, datetime]:
        """
        :param tool: A tool that acts on one session.
        :return: When it was last called for each session, by the session's id.
        """
        return {
            SessionEventArguments.from_json(
                data=call.use.arguments
            ).session_identifier: call.answered_at
            for call in self.transcript.calls_of(tool=tool)
        }

    @cached_property
    def newest_events(self) -> dict[str, EventReading]:
        """
        The last page read of each session's newest events, by the session's id.
        """
        readings = {}
        for call in self.transcript.calls_of(tool=CloudSessionTool.LIST_SESSION_EVENTS):
            arguments = SessionEventArguments.from_json(data=call.use.arguments)
            for answer in call.json_objects:
                page = SessionEventAnswer.from_json(data=answer).page
                if arguments.reads_newest(page=page):
                    readings[arguments.session_identifier] = EventReading(
                        page=page, read_at=call.answered_at
                    )
        return readings

    # %% the boards it read

    @cached_property
    def boards(self) -> tuple[BoardReading, ...]:
        """
        The last reading of the answers on each board.
        """
        boards: dict[str, BoardReading] = {}
        for call in self.transcript.calls_of(tool=ArtifactTool.LIST_DOCUMENTS):
            arguments = DocumentListArguments.from_json(data=call.use.arguments)
            if arguments.collection != ANSWERS_COLLECTION or not call.json_objects:
                continue
            summary, *documents = call.json_objects
            is_complete = not DocumentListSummary.from_json(data=summary).next_cursor
            earlier = boards.get(arguments.board)
            read_at = (
                earlier.read_at if earlier and arguments.cursor else call.answered_at
            )
            answers = {
                answer.item_identifier: answer
                for answer in (earlier.answers if earlier else ())
            }
            for document in documents:
                answer = AnswerDocument.from_json(data=document)
                answers[answer.item_identifier] = BoardAnswer(
                    version=AnswerVersion(
                        board=arguments.board,
                        item_identifier=answer.item_identifier,
                        version=answer.version,
                    ),
                    content=answer.data,
                    read_at=call.answered_at,
                )
            boards[arguments.board] = BoardReading(
                board=arguments.board,
                read_at=read_at,
                is_complete=is_complete,
                answers=tuple(
                    answer
                    for answer in answers.values()
                    if not is_complete or answer.read_at >= read_at
                ),
            )
        return tuple(boards.values())
