"""
What an orchestrator read of the sessions it started.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import cached_property

from basstler.orchestration.standing.outside_text import UnreadablePart
from basstler.orchestration.standing.paged_reading import PagedReading
from basstler.orchestration.standing.sessions.events import (
    SessionCallArguments,
    SessionEventAnswer,
    SessionEventArguments,
)
from basstler.orchestration.standing.sessions.judgement import (
    EventReading,
    ListedRow,
    SessionFacts,
)
from basstler.orchestration.standing.sessions.listing import (
    SessionListPage,
    SessionRow,
    SessionStatus,
)
from basstler.orchestration.standing.transcript import OrchestratorTranscript, ToolCall
from basstler.session_tool import CloudSessionTool


@dataclass(frozen=True)
class StartedSessions:
    """
    The sessions an orchestrator started, as its tool calls show them.
    """

    transcript: OrchestratorTranscript
    """
    What the orchestrator called.
    """

    # %% the list

    @cached_property
    def list_readings(self) -> list[PagedReading[SessionListPage]]:
        """
        Every reading of the list, oldest first.
        """
        pages = (
            SessionListPage.from_call(call=call)
            for call in self.transcript.calls_of(tool=CloudSessionTool.LIST_SESSIONS)
        )
        return PagedReading.split(pages=[page for page in pages if page])

    @property
    def newest_list(self) -> PagedReading[SessionListPage] | None:
        """
        The last reading of the list, ``None`` when it was never read.
        """
        return self.list_readings[-1] if self.list_readings else None

    @property
    def started_since_list(self) -> int:
        """
        How many sessions were started after the last reading of the list began.
        """
        newest = self.newest_list
        if newest is None:
            return 0
        started = self.transcript.calls_of(tool=CloudSessionTool.CREATE_SESSION)
        return len([call for call in started if call.at > newest.begun_at])

    @cached_property
    def listed_rows(self) -> dict[str, ListedRow]:
        """
        Each session as the newest list showing it has it, by its id.
        """
        return {
            row.identifier: ListedRow(
                row=row,
                read_at=page.read_at,
                is_in_newest_list=reading is self.newest_list,
            )
            for reading in self.list_readings
            for page in reading.pages
            for row in page.rows
        }

    # %% each session

    @cached_property
    def event_readings(self) -> dict[str, list[EventReading]]:
        """
        Every reading of each session's newest events, oldest first, by its id.
        """
        readings: dict[str, list[EventReading]] = {}
        for call in self.transcript.calls_of(tool=CloudSessionTool.LIST_SESSION_EVENTS):
            arguments = SessionEventArguments.read_or_none(data=call.use.arguments)
            if arguments is None:
                continue
            answers = [
                SessionEventAnswer.read_or_none(data=data) for data in call.read.objects
            ]
            answer = answers[0] if answers and not call.read.is_damaged else None
            if answer is None or arguments.reads_newest(page=answer.page):
                readings.setdefault(arguments.session_identifier, []).append(
                    EventReading(page=answer and answer.page, read_at=call.at)
                )
        return readings

    @staticmethod
    def last_called_at(*, calls: Iterable[ToolCall]) -> dict[str, datetime]:
        """
        :param calls: Calls that each act on one session.
        :return: When the last one was made for each session, by the session's id.
        """
        named = (
            (SessionCallArguments.read_or_none(data=call.use.arguments), call.at)
            for call in calls
        )
        return {
            arguments.session_identifier: at for arguments, at in named if arguments
        }

    def open_sessions(
        self, *, now: datetime, current_within: timedelta
    ) -> list[SessionFacts]:
        """
        :param now: When they are judged.
        :param current_within: How long after it was read a result still counts.
        :return: What is known of each session that is not archived.
        """
        archived_at = self.last_called_at(
            calls=(
                call
                for call in self.transcript.calls_of(
                    tool=CloudSessionTool.ARCHIVE_SESSION
                )
                if call.result
            )
        )
        messaged_at = self.last_called_at(
            calls=self.transcript.calls_of(tool=CloudSessionTool.MESSAGE_SESSION)
        )
        facts = []
        for identifier, listed in self.listed_rows.items():
            is_archived = (
                isinstance(listed.row, SessionRow)
                and listed.row.status is SessionStatus.ARCHIVED
            )
            if (
                is_archived
                or archived_at.get(identifier, listed.read_at) > listed.read_at
            ):
                continue
            readings = self.event_readings.get(identifier, [])
            readable = [reading for reading in readings if reading.page]
            facts.append(
                SessionFacts(
                    listed=listed,
                    newest_list_is_complete=self.newest_list is not None
                    and self.newest_list.is_complete,
                    newest_events=readings[-1] if readings else None,
                    newest_readable_events=readable[-1] if readable else None,
                    messaged_at=messaged_at.get(identifier),
                    now=now,
                    current_within=current_within,
                )
            )
        return facts

    # %% what could not be read

    @property
    def unreadable_parts(self) -> Iterator[UnreadablePart]:
        """
        Everything passed over in the readings that count, one entry each.
        """
        for page in self.newest_list.pages if self.newest_list else ():
            if page.is_damaged:
                yield UnreadablePart.SESSION_LIST
            yield from [UnreadablePart.SESSION_ROW] * page.unreadable_row_count
        for readings in self.event_readings.values():
            if readings[-1].ends_unreadable:
                yield UnreadablePart.SESSION_EVENTS
        for tool in (
            CloudSessionTool.MESSAGE_SESSION,
            CloudSessionTool.ARCHIVE_SESSION,
            CloudSessionTool.LIST_SESSION_EVENTS,
        ):
            for call in self.transcript.calls_of(tool=tool):
                if SessionCallArguments.read_or_none(data=call.use.arguments) is None:
                    yield UnreadablePart.SESSION_CALL
