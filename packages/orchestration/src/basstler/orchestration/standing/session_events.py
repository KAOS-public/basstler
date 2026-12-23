"""
The events of a session, as the tool listing them answers, and what each shows of where
the session stands.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AliasPath, Field

from basstler.json_model import ValidatedJSONModel
from basstler.session_tool import BuiltInTool

CATCH_ALL = "internal_anthropic_catchall"
"""
The key every kind of event keeps its content under.
"""

# %% what an event shows


class EventMeaning(StrEnum):
    """
    What an event shows of its session, as long as nothing follows it.
    """

    PLACE_REFUSED = "place_refused"
    """
    The session was not started because too many run already.
    """

    FAILED = "failed"
    """
    The start or the turn ended on an error.
    """

    TURN_OVER = "turn_over"
    """
    The turn ended without an error.
    """

    ASKS = "asks"
    """
    The turn waits for an answer to a question.
    """

    WORKS = "works"
    """
    The session starts or goes on.
    """

    NOTHING = "nothing"
    """
    The event says nothing about where the session stands.
    """


class SessionEvent(ValidatedJSONModel):
    """
    One event of a session.
    """

    created_at: datetime
    """
    When it happened.
    """

    @property
    def meaning(self) -> EventMeaning:
        """
        What it shows of its session.
        """
        return EventMeaning.NOTHING

    @property
    def text(self) -> str:
        """
        What it says, empty when it says nothing worth quoting.
        """
        return ""


# %% the steps of a start


class StartStep(ValidatedJSONModel):
    """
    What is recorded of one step of a session's start.
    """

    status: Annotated[str, Field(alias="step_status")]
    """
    Whether the step started, completed or failed.
    """

    limit: Annotated[str | None, Field(alias="provision_limit_category")] = None
    """
    The limit that made the step fail.
    """


class StartStepLog(ValidatedJSONModel):
    """
    The log entry of one step of a session's start.
    """

    content: str
    """
    What the entry says.
    """

    step: Annotated[StartStep, Field(alias="extra")]
    """
    The step.
    """


class StartStepEvent(SessionEvent):
    """
    A step of a session's start began, completed or failed.
    """

    log: Annotated[
        StartStepLog,
        Field(validation_alias=AliasPath("env_manager_log", CATCH_ALL, "data")),
    ]
    """
    What was recorded of it.
    """

    @property
    def meaning(self) -> EventMeaning:
        """
        :attr:`SessionEvent.meaning` of the step's status.
        """
        if self.log.step.status != "failed":
            return EventMeaning.WORKS
        if self.log.step.limit == "org_container_limit":
            return EventMeaning.PLACE_REFUSED
        return EventMeaning.FAILED

    @property
    def text(self) -> str:
        """
        :attr:`SessionEvent.text`, as the log has it.
        """
        return self.log.content


# %% the turn


class TurnOutcome(ValidatedJSONModel):
    """
    How a turn ended.
    """

    is_error: bool
    """
    Whether it ended on an error.
    """

    result: str = ""
    """
    The last thing the session said in it.
    """

    errors: tuple[str, ...] = ()
    """
    The errors it ended on.
    """


class TurnEndEvent(SessionEvent):
    """
    A turn ended.
    """

    outcome: Annotated[
        TurnOutcome, Field(validation_alias=AliasPath("result", CATCH_ALL))
    ]
    """
    How it ended.
    """

    @property
    def meaning(self) -> EventMeaning:
        """
        :attr:`SessionEvent.meaning` of an end with or without an error.
        """
        return EventMeaning.FAILED if self.outcome.is_error else EventMeaning.TURN_OVER

    @property
    def text(self) -> str:
        """
        :attr:`SessionEvent.text`: the errors, or else the last thing said.
        """
        return " ".join(self.outcome.errors) or self.outcome.result


class Question(ValidatedJSONModel):
    """
    One question put to the user.
    """

    text: Annotated[str, Field(alias="question")]
    """
    The question.
    """


class QuestionInput(ValidatedJSONModel):
    """
    The input of a call asking the user.
    """

    questions: list[Question]
    """
    What is asked.
    """


class QuestionRequest(ValidatedJSONModel):
    """
    A session's request for an answer of the user.
    """

    tool: Annotated[Literal[BuiltInTool.ASK_USER], Field(alias="tool_name")]
    """
    The tool that asks.
    """

    call: Annotated[QuestionInput, Field(alias="input")]
    """
    The questions.
    """


class QuestionEvent(SessionEvent):
    """
    A session asked the user something in the middle of its turn.
    """

    request: Annotated[
        QuestionRequest,
        Field(validation_alias=AliasPath("control_request", CATCH_ALL, "request")),
    ]
    """
    What it asked.
    """

    @property
    def meaning(self) -> EventMeaning:
        """
        :attr:`SessionEvent.meaning` of a session waiting for the user's answer.
        """
        return EventMeaning.ASKS

    @property
    def text(self) -> str:
        """
        :attr:`SessionEvent.text`: every question.
        """
        return " ".join(question.text for question in self.request.call.questions)


class PermissionRequest(ValidatedJSONModel):
    """
    A session's request to be allowed a tool call.
    """

    waits_for_user: Annotated[Literal[True], Field(alias="requires_user_interaction")]
    """
    That only the user can answer it.
    """

    tool: Annotated[str, Field(alias="tool_name")]
    """
    The tool it wants to call.
    """


class PermissionEvent(SessionEvent):
    """
    A session waits for the user to allow a tool call.
    """

    request: Annotated[
        PermissionRequest,
        Field(validation_alias=AliasPath("control_request", CATCH_ALL, "request")),
    ]
    """
    What it wants to do.
    """

    @property
    def meaning(self) -> EventMeaning:
        """
        :attr:`SessionEvent.meaning` of a session waiting for the user's permission.
        """
        return EventMeaning.ASKS

    @property
    def text(self) -> str:
        """
        :attr:`SessionEvent.text`: which tool it wants to call.
        """
        return f"May it call {self.request.tool}?"


class MessageEvent(SessionEvent):
    """
    The session said something or called a tool.
    """

    message: Annotated[
        dict[str, object], Field(validation_alias=AliasPath("assistant", CATCH_ALL))
    ]
    """
    What it said or called.
    """

    @property
    def meaning(self) -> EventMeaning:
        """
        :attr:`SessionEvent.meaning` of a session at work.
        """
        return EventMeaning.WORKS


class RequestAnsweredEvent(SessionEvent):
    """
    A question or a request of the session was answered.
    """

    response: Annotated[
        dict[str, object],
        Field(validation_alias=AliasPath("control_response", CATCH_ALL)),
    ]
    """
    The answer.
    """

    @property
    def meaning(self) -> EventMeaning:
        """
        :attr:`SessionEvent.meaning` of a session at work again.
        """
        return EventMeaning.WORKS


# %% the usage limit


class UsageLimit(ValidatedJSONModel):
    """
    What a session was told about its usage limit.
    """

    status: str
    """
    Whether further use is allowed.
    """

    resets_at: Annotated[datetime | None, Field(alias="resetsAt")] = None
    """
    When the limit is lifted.
    """


class UsageLimitEvent(SessionEvent):
    """
    A session was told how much of its usage limit is left.
    """

    limit: Annotated[
        UsageLimit,
        Field(
            validation_alias=AliasPath("rate_limit_event", CATCH_ALL, "rate_limit_info")
        ),
    ]
    """
    What it was told.
    """


# %% a page of events


class SessionEventPage(ValidatedJSONModel):
    """
    One page of a session's events.
    """

    events: Annotated[
        list[
            Annotated[
                StartStepEvent
                | TurnEndEvent
                | QuestionEvent
                | PermissionEvent
                | MessageEvent
                | RequestAnsweredEvent
                | UsageLimitEvent
                | SessionEvent,
                Field(union_mode="left_to_right"),
            ]
        ],
        Field(alias="data"),
    ]
    """
    The events, oldest first.
    """

    has_more: bool = False
    """
    Whether further events lie in the direction asked for.
    """

    @property
    def deciding_event(self) -> SessionEvent | None:
        """
        The newest event that shows where the session stands.
        """
        deciding = [
            event for event in self.events if event.meaning is not EventMeaning.NOTHING
        ]
        return deciding[-1] if deciding else None

    @property
    def refused_limit(self) -> UsageLimit | None:
        """
        The usage limit, when the newest notice of it refuses further use.
        """
        notices = [event for event in self.events if isinstance(event, UsageLimitEvent)]
        if not notices or notices[-1].limit.status != "rejected":
            return None
        return notices[-1].limit


class SessionEventAnswer(ValidatedJSONModel):
    """
    The object the tool answers with.
    """

    page: Annotated[SessionEventPage, Field(alias="ccr")]
    """
    The page asked for.
    """


class DecidingEventKind(StrEnum):
    """
    The kinds of event, as the tool filters them, a session's standing is read from.
    """

    START_STEP = "env_manager_log"
    """
    A :class:`StartStepEvent`.
    """

    MESSAGE = "assistant"
    """
    A :class:`MessageEvent`.
    """

    TURN_END = "result"
    """
    A :class:`TurnEndEvent`.
    """

    REQUEST = "control_request"
    """
    A :class:`QuestionEvent` or a :class:`PermissionEvent`.
    """

    REQUEST_ANSWERED = "control_response"
    """
    A :class:`RequestAnsweredEvent`.
    """

    USAGE_LIMIT = "rate_limit_event"
    """
    A :class:`UsageLimitEvent`.
    """


class SessionEventArguments(ValidatedJSONModel):
    """
    What the events were asked for by.
    """

    session_identifier: Annotated[str, Field(alias="session_id")]
    """
    The session.
    """

    kinds: list[str] | None = None
    """
    The kinds asked for, ``None`` for every kind.
    """

    after_id: str | None = None
    """
    The event the page follows.
    """

    before_id: str | None = None
    """
    The event the page precedes.
    """

    def reads_newest(self, *, page: SessionEventPage) -> bool:
        """
        :param page: The page answered.
        :return: Whether it holds the session's newest events, no deciding kind left out.
        """
        every_kind = self.kinds is None or set(DecidingEventKind) <= set(self.kinds)
        reaches_end = self.after_id is None or not page.has_more
        return every_kind and self.before_id is None and reaches_end
