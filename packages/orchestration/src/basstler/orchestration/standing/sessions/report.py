"""
Where an orchestrator's sessions stand, as printed text.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property

from basstler.class_property import classproperty
from basstler.orchestration.locations import OrchestrationLocation
from basstler.orchestration.standing.outside_text import OutsideText, UnreadablePart
from basstler.orchestration.standing.part import StandingPart
from basstler.orchestration.standing.sessions.judgement import (
    MissingFact,
    SessionStanding,
    StandingState,
)
from basstler.orchestration.standing.sessions.started import StartedSessions
from basstler.session_tool import CloudSessionTool


@dataclass(frozen=True, kw_only=True)
class SessionGroup:
    """
    The sessions with one next step.
    """

    next_step: str
    """
    What the orchestrator does about them.
    """

    sessions: list[SessionStanding]
    """
    The sessions, the longest in their state first.
    """


@dataclass(frozen=True, kw_only=True)
class SessionsReport(StandingPart):
    """
    Where every open session an orchestrator started stands.
    """

    started: StartedSessions
    """
    What was read of the sessions.
    """

    @classproperty
    def template(cls) -> str:
        return OrchestrationLocation.SESSIONS_TEMPLATE.name

    @cached_property
    def sessions(self) -> tuple[SessionStanding, ...]:
        """
        Every session that is not archived.
        """
        return tuple(
            facts.standing
            for facts in self.started.open_sessions(
                now=self.now, current_within=self.current_within
            )
        )

    @property
    def groups(self) -> list[SessionGroup]:
        """
        The sessions by what the orchestrator does about them, in the order it matters.
        """
        ordered = sorted(self.sessions, key=lambda session: session.moment or self.now)
        groups = [
            SessionGroup(
                next_step=f"{state.next_step}: {missing}"
                if missing
                else state.next_step,
                sessions=[
                    session
                    for session in ordered
                    if session.state is state and session.missing is missing
                ],
            )
            for state in StandingState
            for missing in (None, *MissingFact)
        ]
        return [group for group in groups if group.sessions]

    @property
    def unreadable_parts(self) -> Iterator[UnreadablePart]:
        """
        :attr:`StandingPart.unreadable_parts` of the list, the events and the calls.
        """
        return self.started.unreadable_parts

    @property
    def text(self) -> str:
        """
        :attr:`StandingPart.text`.
        """
        return self.render_template(
            part=self,
            OutsideText=OutsideText,
            LIST_SESSIONS=CloudSessionTool.LIST_SESSIONS,
        ).strip()
