"""
The list of an orchestrator's sessions, as the tool listing them answers.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from typing import Annotated, Self

from pydantic import AwareDatetime, Field

from basstler.json_model import ValidatedJSONModel
from basstler.orchestration.standing.outside_text import OutsideJSONModel
from basstler.orchestration.standing.paged_reading import ReadPage
from basstler.orchestration.standing.transcript import ToolCall

# %% what the list says of a session


class SessionStatus(StrEnum):
    """
    What a session is doing, as the list calls it.
    """

    PENDING = "SESSION_STATUS_PENDING"
    """
    It has not started, whether its start is under way or was refused.
    """

    RUNNING = "SESSION_STATUS_RUNNING"
    """
    A turn of it is under way, a question in its middle included.
    """

    IDLE = "SESSION_STATUS_IDLE"
    """
    No turn of it is under way.
    """

    ARCHIVED = "SESSION_STATUS_ARCHIVED"
    """
    It is closed.
    """


class SessionBucket(StrEnum):
    """
    The label the list sorts a session under.
    """

    WORKING = "SESSION_STATUS_BUCKET_WORKING"
    """
    It works, or never started.
    """

    BLOCKED = "SESSION_STATUS_BUCKET_BLOCKED"
    """
    Its last turn ended needing something from somebody.
    """

    REVIEW_READY = "SESSION_STATUS_BUCKET_REVIEW_READY"
    """
    Its last turn ended with a result.
    """

    COMPLETED = "SESSION_STATUS_BUCKET_COMPLETED"
    """
    Its work is called finished.
    """

    FAILED = "SESSION_STATUS_BUCKET_FAILED"
    """
    Its last turn ended on an error.
    """


class TurnSummary(ValidatedJSONModel):
    """
    What is said of a session's last turn.
    """

    recent_action: str | None = None
    """
    What the session did last.
    """

    needs_action: str | None = None
    """
    What it needs from somebody.
    """


class NamedRow(ValidatedJSONModel):
    """
    One session of the list, of which nothing but its name need be readable.
    """

    identifier: Annotated[str, Field(alias="id")]
    """
    The session's id.
    """

    title: str = ""
    """
    Its title.
    """


class SessionRow(NamedRow):
    """
    One session of the list.
    """

    updated_at: AwareDatetime = Field(kw_only=True)
    """
    When it last changed, which the list can report hours late for a running session.
    """

    status: Annotated[
        SessionStatus | str,
        Field(alias="session_status", union_mode="left_to_right"),
    ] = ""
    """
    Its status, as text when it is none this program knows.
    """

    bucket: Annotated[
        SessionBucket | str, Field(alias="status_bucket", union_mode="left_to_right")
    ] = ""
    """
    Its label, as text when it is none this program knows.
    """

    last_turn: Annotated[TurnSummary | None, Field(alias="post_turn_summary")] = None
    """
    What is said of its last turn.
    """

    @property
    def last_action(self) -> str:
        """
        What the session is said to have done last, empty when nothing is said.
        """
        return (self.last_turn and self.last_turn.recent_action) or ""

    @property
    def request(self) -> str:
        """
        What the session is said to need, empty when nothing is said.
        """
        return (self.last_turn and self.last_turn.needs_action) or ""


# %% a page of the list


class SessionListAnswer(OutsideJSONModel):
    """
    One page of the list, as the tool answers it.
    """

    rows: Annotated[
        list[
            Annotated[SessionRow | NamedRow | object, Field(union_mode="left_to_right")]
        ],
        Field(alias="data"),
    ]
    """
    The sessions on it.
    """

    has_more: bool = False
    """
    Whether further pages follow.
    """

    last_identifier: Annotated[str | None, Field(alias="last_id")] = None
    """
    The id the next page is asked for by.
    """


class SessionListEnvelope(OutsideJSONModel):
    """
    The object the tool answers with.
    """

    answer: Annotated[SessionListAnswer, Field(alias="ccr")]
    """
    The page asked for.
    """


class SessionListArguments(OutsideJSONModel):
    """
    What the list was asked for by.
    """

    children: bool = False
    """
    Whether only the sessions the caller started were asked for.
    """

    after_id: str | None = None
    """
    The id the page follows.
    """

    before_id: str | None = None
    """
    The id the page precedes.
    """


@dataclass(frozen=True, kw_only=True)
class SessionListPage(ReadPage):
    """
    One page of the list, readable or not.
    """

    answer: SessionListAnswer | None
    """
    What the tool answered, ``None`` when it could not be read.
    """

    @classmethod
    def from_call(cls, *, call: ToolCall) -> Self | None:
        """
        :param call: A call listing sessions.
        :return: The page it answered, ``None`` when it did not list, from its beginning
            on, the sessions the caller started.
        """
        arguments = SessionListArguments.read_or_none(data=call.use.arguments)
        if arguments is None or not arguments.children or arguments.before_id:
            return None
        envelopes = [
            SessionListEnvelope.read_or_none(data=data) for data in call.read.objects
        ]
        envelope = envelopes[0] if envelopes else None
        return cls(
            asked_for_by=arguments.after_id or None,
            read_at=call.at,
            is_damaged=call.read.is_damaged or envelope is None,
            answer=envelope and envelope.answer,
        )

    @property
    def next_page_key(self) -> str | None:
        """
        :attr:`ReadPage.next_page_key`, the last id on a page others follow.
        """
        if self.answer is None or not self.answer.has_more:
            return None
        return self.answer.last_identifier

    @cached_property
    def rows(self) -> tuple[NamedRow, ...]:
        """
        The sessions on it whose name could be read.
        """
        listed = self.answer.rows if self.answer else ()
        return tuple(row for row in listed if isinstance(row, NamedRow))

    @property
    def unreadable_row_count(self) -> int:
        """
        How many of its rows could not be read whole.
        """
        listed = self.answer.rows if self.answer else ()
        return len([row for row in listed if not isinstance(row, SessionRow)])
