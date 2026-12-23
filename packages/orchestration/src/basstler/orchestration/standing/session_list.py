"""
The list of an orchestrator's sessions, as the tool listing them answers.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import Field

from basstler.json_model import ValidatedJSONModel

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


class SessionRow(ValidatedJSONModel):
    """
    One session of the list.
    """

    identifier: Annotated[str, Field(alias="id")]
    """
    The session's id.
    """

    updated_at: datetime
    """
    When it last changed, which the list can report hours late for a running session.
    """

    title: str = ""
    """
    Its title.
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


class SessionListPage(ValidatedJSONModel):
    """
    One page of the list.
    """

    rows: Annotated[list[SessionRow], Field(alias="data")]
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


class SessionListAnswer(ValidatedJSONModel):
    """
    The object the tool answers with.
    """

    page: Annotated[SessionListPage, Field(alias="ccr")]
    """
    The page asked for.
    """


class SessionListArguments(ValidatedJSONModel):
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

    @property
    def starts_reading(self) -> bool:
        """
        Whether the page is the first of the list.
        """
        return self.after_id is None and self.before_id is None
