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

from basstler.orchestration.standing.sessions.events import (
    CLOCK_TOLERANCE,
    EventMeaning,
    SessionEvent,
    SessionEventPage,
)
from basstler.orchestration.standing.sessions.listing import (
    NamedRow,
    SessionBucket,
    SessionRow,
    SessionStatus,
)
from basstler.session_tool import CloudSessionTool

# %% the states


class TimeLabel(StrEnum):
    """
    What the time printed with a session is.
    """

    SINCE = "since"
    """
    When it came into its state.
    """

    LAST_SIGN = "last sign"
    """
    When it last showed anything.
    """

    UNTIL = "until"
    """
    When the limit it stopped at is lifted.
    """

    LIFTED = "limit lifted"
    """
    When the limit it stopped at was lifted, in the past.
    """


class StandingState(StrEnum):
    """
    Where a session stands, with the orchestrator's next step, in the order they matter.
    """

    next_step: str
    """
    What the orchestrator does about a session in this state.
    """

    def __new__(cls, value: str, next_step: str) -> Self:
        """
        :param value: The member's value.
        :param next_step: What the orchestrator does about such a session.
        """
        member = str.__new__(cls, value)
        member._value_ = value
        member.next_step = next_step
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
        "Stopped at a usage limit: send one message once it is lifted",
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
    )
    """
    It counts as working but has shown nothing for long.
    """

    NOT_CHECKED = "not_checked", "Not checked"
    """
    The results read so far cannot tell where it stands.
    """

    DONE = "done", "Done and still open: read its result, archive it if that was all"
    """
    Its last turn ended well and nothing of it runs any more.
    """

    RUNS = "runs", "Runs: nothing to do"
    """
    It works or starts.
    """


class MissingFact(StrEnum):
    """
    What has to be read before a session's standing can be told, as the call reading it.
    """

    NEWEST_EVENTS = (
        f"call {CloudSessionTool.LIST_SESSION_EVENTS} for each, then run this again"
    )
    """
    The session's newest events.
    """

    CURRENT_LIST = (
        f"call {CloudSessionTool.LIST_SESSIONS} with children=true, then run this again"
    )
    """
    A list of the sessions read just now.
    """

    MISSING_SESSION = (
        f"not in the newest list, call {CloudSessionTool.READ_SESSION} to see why"
    )
    """
    The session itself, which the newest whole list no longer shows.
    """

    UNREADABLE_SESSION = (
        f"damaged in the list, call {CloudSessionTool.READ_SESSION} to see them"
    )
    """
    The session itself, whose row in the list cannot be read.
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

    moment: datetime | None = None
    """
    The time that matters in this state, :attr:`moment_label` says of what.
    """

    moment_label: TimeLabel = TimeLabel.SINCE
    """
    What :attr:`moment` is.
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

    page: SessionEventPage | None
    """
    The page, ``None`` when it could not be read.
    """

    read_at: datetime
    """
    When it was read.
    """

    @property
    def ends_unreadable(self) -> bool:
        """
        Whether it cannot show where the session stood.
        """
        return self.page is None or self.page.ends_unreadable


@dataclass(frozen=True, kw_only=True)
class ListedRow:
    """
    A session as the newest list showing it has it.
    """

    row: NamedRow
    """
    Its row.
    """

    read_at: datetime
    """
    When that list was read.
    """

    is_in_newest_list: bool
    """
    Whether no newer list was begun since.
    """


@dataclass(frozen=True, kw_only=True)
class SessionFacts:
    """
    Everything the orchestrator read of one session that says where it stands.
    """

    listed: ListedRow
    """
    The session as last listed.
    """

    newest_list_is_complete: bool
    """
    Whether the newest list was read whole, to its last page.
    """

    newest_events: EventReading | None
    """
    Its newest events, as last read.
    """

    newest_readable_events: EventReading | None
    """
    Its newest events, as last read without damage.
    """

    messaged_at: datetime | None
    """
    When the orchestrator last sent it a message.
    """

    now: datetime
    """
    When it is judged.
    """

    current_within: timedelta
    """
    How long after it was read a result still says how things are.
    """

    silent_after: timedelta = timedelta(minutes=60)
    """
    How long a working session may show nothing before it counts as silent.
    """

    # %% which fact counts

    @property
    def standing(self) -> SessionStanding:
        """
        Where the session stands.
        """
        row = self.listed.row
        is_gone = not self.listed.is_in_newest_list and self.newest_list_is_complete
        if is_gone:
            return self.not_checked(missing=MissingFact.MISSING_SESSION)
        if not isinstance(row, SessionRow):
            return self.not_checked(missing=MissingFact.UNREADABLE_SESSION)
        judged = JudgedSession(facts=self, row=row)
        if judged.open_question:
            return judged.standing_by_event(event=judged.open_question)
        if not self.listed.is_in_newest_list or not self.is_current(
            read_at=self.listed.read_at
        ):
            return self.not_checked(missing=MissingFact.CURRENT_LIST)
        reading = self.newest_events
        if (
            reading
            and reading.ends_unreadable
            and self.is_current(read_at=reading.read_at)
        ):
            return self.not_checked(missing=MissingFact.NEWEST_EVENTS)
        if judged.deciding_event:
            return judged.standing_by_event(event=judged.deciding_event)
        return judged.standing_by_list

    def is_current(self, *, read_at: datetime) -> bool:
        """
        :param read_at: When a result was read.
        :return: Whether it still says how things are.
        """
        return self.now - read_at <= self.current_within

    def not_checked(self, *, missing: MissingFact) -> SessionStanding:
        """
        :param missing: What has to be read first.
        :return: That nothing can be said yet.
        """
        return SessionStanding(
            session_identifier=self.listed.row.identifier,
            title=self.listed.row.title,
            state=StandingState.NOT_CHECKED,
            missing=missing,
        )


@dataclass(frozen=True, kw_only=True)
class JudgedSession:
    """
    A session whose row could be read, with what its facts say of it.
    """

    facts: SessionFacts
    """
    The facts.
    """

    row: SessionRow
    """
    Its row.
    """

    # %% the event that counts

    @cached_property
    def newest_event(self) -> SessionEvent | None:
        """
        The newest event read that shows where the session stood, ``None`` when a
        message to the session may have changed that.
        """
        reading = self.facts.newest_readable_events
        event = reading and reading.page and reading.page.deciding_event
        if not event or self.is_answered_by_message(event=event):
            return None
        return event

    @property
    def is_unchanged_since_event(self) -> bool:
        """
        Whether the list shows no change of the session after :attr:`newest_event`.
        """
        return (
            self.newest_event is not None
            and self.row.updated_at <= self.newest_event.created_at + CLOCK_TOLERANCE
        )

    @property
    def open_question(self) -> SessionEvent | None:
        """
        A question of the session nothing shows an answer to, however long ago it was
        read.
        """
        event = self.newest_event
        if event is None or event.meaning is not EventMeaning.ASKS:
            return None
        return event if self.is_unchanged_since_event else None

    @property
    def deciding_event(self) -> SessionEvent | None:
        """
        The event showing where the session stands, ``None`` when the events read are
        older than what the list says.
        """
        reading = self.facts.newest_readable_events
        event = self.newest_event
        if (
            reading is None
            or event is None
            or not self.facts.is_current(read_at=reading.read_at)
        ):
            return None
        if reading.read_at >= self.facts.listed.read_at:
            return event
        if self.row.status is SessionStatus.RUNNING:
            return event if event.meaning is EventMeaning.WORKS else None
        return event if self.is_unchanged_since_event else None

    def is_answered_by_message(self, *, event: SessionEvent) -> bool:
        """
        :param event: The session's newest event read.
        :return: Whether the orchestrator's last message may have changed what the event
            shows.
        """
        messaged_at = self.facts.messaged_at
        reading = self.facts.newest_readable_events
        if messaged_at is None or reading is None:
            return False
        if reading.read_at < messaged_at:
            return True
        return (
            self.row.status is not SessionStatus.RUNNING
            and event.created_at < messaged_at - CLOCK_TOLERANCE
        )

    @property
    def may_have_been_woken(self) -> bool:
        """
        Whether the orchestrator sent a message the list does not show an outcome of.
        """
        messaged_at = self.facts.messaged_at
        return (
            messaged_at is not None
            and min(self.row.updated_at - CLOCK_TOLERANCE, self.facts.listed.read_at)
            <= messaged_at
        )

    # %% what an event says

    def standing_by_event(self, *, event: SessionEvent) -> SessionStanding:
        """
        :param event: The event that shows where the session stands.
        :return: What it shows.
        """
        match event.meaning:
            case EventMeaning.PLACE_REFUSED:
                return self.stands(
                    state=StandingState.WAITS_FOR_PLACE, moment=event.created_at
                )
            case EventMeaning.FAILED:
                return self.failed_standing(event=event)
            case EventMeaning.ASKS:
                return self.stands(
                    state=StandingState.ASKS, detail=event.text, moment=event.created_at
                )
            case EventMeaning.TURN_OVER:
                return self.standing_after_turn(event=event)
            case _:
                return self.working_standing(last_sign=event.created_at)

    def standing_after_turn(self, *, event: SessionEvent) -> SessionStanding:
        """
        :param event: The end of the session's last turn.
        :return: Where the session stands after it.
        """
        if event.created_at > self.facts.listed.read_at:
            return self.facts.not_checked(missing=MissingFact.CURRENT_LIST)
        if self.row.status is SessionStatus.IDLE:
            return self.idle_standing
        return self.working_standing(last_sign=event.created_at)

    def failed_standing(self, *, event: SessionEvent) -> SessionStanding:
        """
        :param event: The error the session stopped on.
        :return: Whether it was the usage limit or something else.
        """
        reading = self.facts.newest_readable_events
        limit = reading and reading.page and reading.page.limit_behind(error=event)
        if not limit:
            return self.stands(
                state=StandingState.STOPPED_ON_ERROR,
                detail=event.text,
                moment=event.created_at,
            )
        is_lifted = limit.resets_at is not None and limit.resets_at <= self.facts.now
        return self.stands(
            state=StandingState.STOPPED_AT_USAGE_LIMIT,
            moment=limit.resets_at,
            moment_label=TimeLabel.LIFTED if is_lifted else TimeLabel.UNTIL,
        )

    def working_standing(self, *, last_sign: datetime) -> SessionStanding:
        """
        :param last_sign: When the session last showed anything.
        :return: Whether it runs or has gone silent.
        """
        is_silent = self.facts.now - last_sign > self.facts.silent_after
        return self.stands(
            state=StandingState.SILENT if is_silent else StandingState.RUNS,
            moment=last_sign,
            moment_label=TimeLabel.LAST_SIGN,
        )

    # %% what the list says

    @property
    def standing_by_list(self) -> SessionStanding:
        """
        Where the session stands when only the list says so, which hides a question in
        the middle of a turn.
        """
        if self.row.status is SessionStatus.IDLE and not self.may_have_been_woken:
            return self.idle_standing
        return self.facts.not_checked(missing=MissingFact.NEWEST_EVENTS)

    @property
    def idle_standing(self) -> SessionStanding:
        """
        Where the session stands when no turn of it is under way.
        """
        updated_at = self.row.updated_at
        if self.row.bucket is SessionBucket.WORKING:
            is_recent = self.facts.now - updated_at <= self.facts.silent_after
            return (
                self.working_standing(last_sign=updated_at)
                if is_recent
                else self.facts.not_checked(missing=MissingFact.NEWEST_EVENTS)
            )
        if self.row.bucket is SessionBucket.BLOCKED or self.row.request:
            return self.stands(
                state=StandingState.ASKS, detail=self.row.request, moment=updated_at
            )
        if self.row.bucket in (SessionBucket.REVIEW_READY, SessionBucket.COMPLETED):
            return self.stands(
                state=StandingState.DONE, detail=self.row.last_action, moment=updated_at
            )
        return self.facts.not_checked(missing=MissingFact.NEWEST_EVENTS)

    def stands(
        self,
        *,
        state: StandingState,
        detail: str = "",
        moment: datetime | None,
        moment_label: TimeLabel = TimeLabel.SINCE,
    ) -> SessionStanding:
        """
        :param state: The state the facts show.
        :param detail: What was said of it.
        :param moment: The time that matters in it.
        :param moment_label: What that time is.
        :return: The standing of the session in that state.
        """
        return SessionStanding(
            session_identifier=self.row.identifier,
            title=self.row.title,
            state=state,
            detail=detail,
            moment=moment,
            moment_label=moment_label,
        )
