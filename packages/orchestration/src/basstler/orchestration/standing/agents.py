"""
The agents an orchestrator started inside its own session.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from functools import cached_property
from typing import Annotated

from pydantic import Field

from basstler.class_property import classproperty
from basstler.orchestration.locations import OrchestrationLocation
from basstler.orchestration.standing.outside_text import (
    OutsideJSONModel,
    OutsideText,
    UnreadablePart,
)
from basstler.orchestration.standing.part import StandingPart
from basstler.orchestration.standing.transcript import (
    OrchestratorTranscript,
    ToolCall,
)
from basstler.regular_expression import (
    Anchor,
    CharacterClass,
    MarkupElement,
    MarkupTag,
    RegularExpression,
    Separator,
    Wildcard,
)
from basstler.session_tool import BuiltInTool

# %% how Claude Code words it


class AgentPart(StrEnum):
    """
    The parts of Claude Code's words about an agent.
    """

    IDENTIFIER = "identifier"
    """
    The agent's id.
    """

    STATUS = "status"
    """
    How its work ended.
    """


AGENT_START = RegularExpression.sequence(
    Anchor.TEXT_START,
    "Async agent launched",
    Wildcard.ANY_CHARACTER.zero_or_more(shortest=True),
    "agentId: ",
    CharacterClass.WORD_CHARACTER.one_or_more().captured_as(group=AgentPart.IDENTIFIER),
).compiled()
"""
The result of starting an agent that works in the background.

>>> AGENT_START.search("Async agent launched.\\nagentId: a1 (internal)")["identifier"]
'a1'
>>> AGENT_START.search("The report quotes: Async agent launched. agentId: a1")
"""

AGENT_END = RegularExpression.sequence(
    Anchor.TEXT_START,
    Separator.WHITESPACE.zero_or_more(),
    MarkupTag("task-notification"),
    Wildcard.ANY_CHARACTER.zero_or_more(shortest=True),
    MarkupElement(
        "task-id",
        CharacterClass.WORD_CHARACTER.one_or_more().captured_as(
            group=AgentPart.IDENTIFIER
        ),
    ),
    Wildcard.ANY_CHARACTER.zero_or_more(shortest=True),
    MarkupElement(
        "status",
        CharacterClass.WORD_CHARACTER.one_or_more().captured_as(group=AgentPart.STATUS),
    ),
).compiled()
"""
The notice that a task of the session ended, an agent or a shell command.

>>> notice = "<task-notification><task-id>a1</task-id><status>failed</status>"
>>> AGENT_END.search(notice)["status"]
'failed'
>>> AGENT_END.search(f"It read: {notice}")
"""


class StartedAgentArguments(OutsideJSONModel):
    """
    What an agent was started with.
    """

    description: str = ""
    """
    What it does, in a few words.
    """

    given_name: Annotated[str | None, Field(alias="name")] = None
    """
    What messages can address it by besides its id.
    """


class MessagedAgentArguments(OutsideJSONModel):
    """
    What a message was sent with.
    """

    recipient: Annotated[str, Field(alias="to")]
    """
    The id of the agent it went to, or the name it was given.
    """


# %% an agent


@dataclass(frozen=True, kw_only=True)
class Agent:
    """
    An agent the session itself started, as it was at one moment.
    """

    identifier: str
    """
    Its id, or that of the call that started it when the answer names none.
    """

    description: str
    """
    What it does, in a few words.
    """

    given_name: str | None
    """
    What messages can address it by besides its id.
    """

    status: str | None
    """
    How its work ended, ``None`` while it runs.
    """

    changed_at: datetime
    """
    When it was started, sent a message or ended.
    """

    @classmethod
    def from_call(cls, *, call: ToolCall) -> Agent:
        """
        :param call: A call starting an agent.
        :return: The agent as the call's answer left it: at work in the background, or
            finished when the answer is its report.
        """
        arguments = StartedAgentArguments.read_or_none(data=call.use.arguments)
        launched = AGENT_START.search(call.result.text) if call.result else None
        is_running = launched is not None or call.result is None
        return cls(
            identifier=(
                launched[AgentPart.IDENTIFIER] if launched else call.use.identifier
            ),
            description=arguments.description if arguments else "",
            given_name=arguments and arguments.given_name,
            status=None if is_running else REPORTED,
            changed_at=call.at,
        )


REPORTED = "completed"
"""
The status of an agent whose report is the answer of the call that started it.
"""


@dataclass(frozen=True, kw_only=True)
class AgentChange:
    """
    Something that set an agent to work again or ended its work.
    """

    address: str
    """
    The agent's id, or the name it was given.
    """

    status: str | None
    """
    How its work ended, ``None`` when it works again.
    """

    at: datetime
    """
    When it happened.
    """


# %% the agents


@dataclass(frozen=True, kw_only=True)
class AgentsReport(StandingPart):
    """
    The agents the session itself started, running and finished.
    """

    transcript: OrchestratorTranscript
    """
    What the orchestrator called and was told.
    """

    named_finished_count: int = 5
    """
    How many of the agents that finished last are named.
    """

    @classproperty
    def template(cls) -> str:
        return OrchestrationLocation.AGENTS_TEMPLATE.name

    @cached_property
    def agents(self) -> list[Agent]:
        """
        Every agent as it is now, the one that changed first ahead.
        """
        started = [
            Agent.from_call(call=call)
            for call in self.transcript.calls_of(tool=BuiltInTool.START_AGENT)
            if call.is_own
        ]
        by_address = {agent.identifier: agent for agent in started} | {
            agent.given_name: agent for agent in started if agent.given_name
        }
        newest = {agent.identifier: agent for agent in started}
        for change in self.changes:
            agent = by_address.get(change.address)
            if agent and change.at >= agent.changed_at:
                newest[agent.identifier] = replace(
                    agent, status=change.status, changed_at=change.at
                )
        return sorted(newest.values(), key=lambda agent: agent.changed_at)

    @property
    def changes(self) -> list[AgentChange]:
        """
        Every message to an agent and every notice that one ended, oldest first.
        """
        messages = [
            (MessagedAgentArguments.read_or_none(data=call.use.arguments), call.at)
            for call in self.transcript.calls_of(tool=BuiltInTool.MESSAGE_AGENT)
            if call.is_own
        ]
        notices = [
            (AGENT_END.search(notice.content), notice.timestamp)
            for notice in self.transcript.queued_notices
        ]
        return sorted(
            [
                *(
                    AgentChange(address=arguments.recipient, status=None, at=at)
                    for arguments, at in messages
                    if arguments
                ),
                *(
                    AgentChange(
                        address=notice[AgentPart.IDENTIFIER],
                        status=notice[AgentPart.STATUS],
                        at=at,
                    )
                    for notice, at in notices
                    if notice
                ),
            ],
            key=lambda change: change.at,
        )

    @property
    def running(self) -> list[Agent]:
        """
        The agents no notice says ended.
        """
        return [agent for agent in self.agents if agent.status is None]

    @property
    def finished(self) -> list[Agent]:
        """
        The agents that ended, the last one first.
        """
        return [agent for agent in reversed(self.agents) if agent.status is not None]

    @property
    def unreadable_parts(self) -> Iterator[UnreadablePart]:
        """
        :attr:`StandingPart.unreadable_parts`: none, a damaged notice leaves its agent
        among the running.
        """
        return iter(())

    @property
    def text(self) -> str:
        """
        :attr:`StandingPart.text`.
        """
        return self.render_template(part=self, OutsideText=OutsideText).strip()
