"""
Where one session of an orchestrator stands, judged from its row of the session list and
its newest events.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from functools import cached_property
from typing import Self

from basstler.orchestration.standing.session_events import (
    EventMeaning,
    SessionEvent,
    SessionEventPage,
)
from basstler.orchestration.standing.session_list import (
    SessionBucket,
    SessionRow,
    SessionStatus,
)

CLOCK_TOLERANCE = timedelta(minutes=1)
"""
How far two times written by different parts of the service may be apart and still mean
the same moment.
"""

# %% the states


class StandingState(StrEnum):
    """
    Where a session stands, with the orchestrator's next step, in the order they matter.
    """

    next_step: str
    """
    What the orchestrator does about a session in this state.
    """

    time_label: str
    """
    What the time printed with such a session is.
    """

    def __new__(cls, value: str, next_step: str, time_label: str = "since") -> Self:
        """
        :param value: The member's value.
        :param next_step: What the orchestrator does about such a session.
        :param time_label: What the time printed with it is.
        """
        member = str.__new__(cls, value)
        member._value_ = value
        member.next_step = next_step
        member.time_label = time_label
        return member

    ASKS = "asks", "Asks something: answer it, or put it to the user"
    """
    It needs an answer or a decision before it goes on.
    """

    STOPPED_ON_ERROR = (
        "stopped_on_error",
        "Stopped on an error: repair the cause, then send one message or start it anew",
    )
    """
    Its start or its last turn failed.
    """

    STOPPED_AT_USAGE_LIMIT = (
        "stopped_at_usage_limit",
        "Stopped at a usage limit: send one message after the time given",
        "until",
    )
    """
    Its last turn ended because the usage limit was reached.
    """

    WAITS_FOR_PLACE = (
        "waits_for_place",
        "Waits for a place, its start was refused: send one message once a place is free",
    )
    """
    Its start was refused because too many sessions ran, and nothing starts it again by
    itself.
    """

    SILENT = (
        "silent",
        "Silent for long: read what it does, then leave or interrupt it",
        "last sign",
    )
    """
    It counts as working but has shown nothing for long.
    """

    NOT_CHECKED = "not_checked", "Not checked: make the call named, then run this again"
    """
    The results read so far cannot tell where it stands.
    """

    DONE = "done", "Done and still open: read its result, archive it if that was all"
    """
    Its last turn ended well and nothing of it runs any more.
    """

    RUNS = "runs", "Runs: nothing to do", "last sign"
    """
    It works or starts.
    """


class MissingFact(StrEnum):
    """
    What has to be read before a session's standing can be told, as the call reading it.
    """

    CURRENT_LIST = "call list_sessions with children=true"
    """
    A list of the sessions read just now.
    """

    NEWEST_EVENTS = "call list_events"
    """
    The session's newest events.
    """


@dataclass(frozen=True, kw_only=True)
class SessionStanding:
    """
    Where one session stands.
    """

    session_identifier: str
    """
    The session's id.
    """

    title: str
    """
    Its title, as somebody else wrote it.
    """

    state: StandingState
    """
    Its state.
    """

    detail: str = ""
    """
    What the session or the service said of it, as somebody else wrote it.
    """

    since: datetime | None = None
    """
    When it came into this state, or when the usage limit it stopped at is lifted.
    """

    missing: MissingFact | None = None
    """
    What has to be read, when :attr:`state` is :attr:`StandingState.NOT_CHECKED`.
    """


# %% the facts about one session


@dataclass(frozen=True, kw_only=True)
class EventReading:
    """
    A page of a session's newest events, with the time it was read.
    """

    page: SessionEventPage
    """
    The page.
    """

    read_at: datetime
    """
    When it was read.
    """


@dataclass(frozen=True, kw_only=True)
class ReadingLimits:
    """
    How old a fact may be before it no longer counts.
    """

    current_within: timedelta = timedelta(minutes=15)
    """
    How long after it was read a result still says how things are.
    """

    silent_after: timedelta = timedelta(minutes=60)
    """
    How long a working session may show nothing before it counts as silent.
    """


@dataclass(frozen=True)
class SessionFacts:
    """
    Everything the orchestrator read of one session that says where it stands.
    """

    row: SessionRow
    """
    The session as the newest list holding it shows it.
    """

    row_read_at: datetime
    """
    When that list was read.
    """

    newest_events: EventReading | None
    """
    Its newest events, as last read.
    """

    messaged_at: datetime | None
    """
    When the orchestrator last sent it a message.
    """

    now: datetime
    """
    When it is judged.
    """

    limits: ReadingLimits
    """
    How old a fact may be.
    """

    @cached_property
    def deciding_event(self) -> SessionEvent | None:
        """
        The event showing where the session stands, ``None`` when the events read are
        older than what the list or a message says.
        """
        reading = self.newest_events
        if reading is None or self.now - reading.read_at > self.limits.current_within:
            return None
        event = reading.page.deciding_event
        if event is None or self.is_answered_by_message(event=event, reading=reading):
            return None
        if reading.read_at >= self.row_read_at:
            return event
        unchanged_since = event.created_at >= self.row.updated_at - CLOCK_TOLERANCE
        is_running = self.row.status is SessionStatus.RUNNING
        return event if unchanged_since and not is_running else None

    def is_answered_by_message(
        self, *, event: SessionEvent, reading: EventReading
    ) -> bool:
        """
        :param event: The session's deciding event.
        :param reading: The reading it comes from.
        :return: Whether the orchestrator's last message may have changed what the event
            shows.
        """
        if self.messaged_at is None:
            return False
        if reading.read_at < self.messaged_at:
            return True
        return (
            self.row.status is not SessionStatus.RUNNING
            and event.created_at < self.messaged_at - CLOCK_TOLERANCE
        )

    @property
    def may_have_been_woken(self) -> bool:
        """
        Whether the orchestrator sent a message the list does not show an outcome of.
        """
        return (
            self.messaged_at is not None
            and self.row.updated_at <= self.messaged_at + CLOCK_TOLERANCE
        )

    @property
    def standing(self) -> SessionStanding:
        """
        Where the session stands.
        """
        if self.now - self.row_read_at > self.limits.current_within:
            return self.not_checked(missing=MissingFact.CURRENT_LIST)
        event = self.deciding_event
        if event is None:
            return self.standing_by_list
        match event.meaning:
            case EventMeaning.PLACE_REFUSED:
                return self.stands(
                    state=StandingState.WAITS_FOR_PLACE, since=event.created_at
                )
            case EventMeaning.FAILED:
                return self.failed_standing(event=event)
            case EventMeaning.ASKS:
                return self.stands(
                    state=StandingState.ASKS, detail=event.text, since=event.created_at
                )
            case EventMeaning.TURN_OVER:
                return self.standing_after_turn(event=event)
            case _:
                return self.working_standing(last_sign=event.created_at)

    @property
    def standing_by_list(self) -> SessionStanding:
        """
        Where the session stands when only the list says so.
        """
        if self.row.status is SessionStatus.RUNNING:
            is_recent = self.now - self.row.updated_at <= self.limits.silent_after
            return (
                self.stands(state=StandingState.RUNS, since=self.row.updated_at)
                if is_recent
                else self.not_checked(missing=MissingFact.NEWEST_EVENTS)
            )
        if self.row.status is SessionStatus.IDLE and not self.may_have_been_woken:
            return self.idle_standing
        return self.not_checked(missing=MissingFact.NEWEST_EVENTS)

    @property
    def idle_standing(self) -> SessionStanding:
        """
        Where the session stands when no turn of it is under way.
        """
        updated_at = self.row.updated_at
        if self.row.bucket is SessionBucket.WORKING:
            return self.working_standing(last_sign=updated_at)
        if self.row.bucket is SessionBucket.BLOCKED or self.row.request:
            return self.stands(
                state=StandingState.ASKS, detail=self.row.request, since=updated_at
            )
        if self.row.bucket in (SessionBucket.REVIEW_READY, SessionBucket.COMPLETED):
            return self.stands(
                state=StandingState.DONE, detail=self.row.last_action, since=updated_at
            )
        return self.not_checked(missing=MissingFact.NEWEST_EVENTS)

    def standing_after_turn(self, *, event: SessionEvent) -> SessionStanding:
        """
        :param event: The end of the session's last turn.
        :return: Where the session stands after it.
        """
        if event.created_at > self.row_read_at:
            return self.not_checked(missing=MissingFact.CURRENT_LIST)
        if self.row.status is SessionStatus.IDLE:
            return self.idle_standing
        return self.working_standing(last_sign=event.created_at)

    def failed_standing(self, *, event: SessionEvent) -> SessionStanding:
        """
        :param event: The error the session stopped on.
        :return: Whether it was the usage limit or something else.
        """
        limit = self.newest_events and self.newest_events.page.refused_limit
        if limit:
            return self.stands(
                state=StandingState.STOPPED_AT_USAGE_LIMIT, since=limit.resets_at
            )
        return self.stands(
            state=StandingState.STOPPED_ON_ERROR,
            detail=event.text,
            since=event.created_at,
        )

    def working_standing(self, *, last_sign: datetime) -> SessionStanding:
        """
        :param last_sign: When the session last showed anything.
        :return: Whether it runs or has gone silent.
        """
        is_silent = self.now - last_sign > self.limits.silent_after
        state = StandingState.SILENT if is_silent else StandingState.RUNS
        return self.stands(state=state, since=last_sign)

    def not_checked(self, *, missing: MissingFact) -> SessionStanding:
        """
        :param missing: What has to be read first.
        :return: That nothing can be said yet.
        """
        return SessionStanding(
            session_identifier=self.row.identifier,
            title=self.row.title,
            state=StandingState.NOT_CHECKED,
            missing=missing,
        )

    def stands(
        self, *, state: StandingState, detail: str = "", since: datetime | None
    ) -> SessionStanding:
        """
        :param state: The state the facts show.
        :param detail: What was said of it.
        :param since: When it came into the state.
        :return: The standing of the session in that state.
        """
        return SessionStanding(
            session_identifier=self.row.identifier,
            title=self.row.title,
            state=state,
            detail=detail,
            since=since,
        )
