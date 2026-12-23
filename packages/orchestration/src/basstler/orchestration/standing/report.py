"""
Where an orchestrator's sessions stand and which answers of the user are new, as one
page of text.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime

from basstler.class_property import classproperty
from basstler.orchestration.command_names import OrchestrationCommand
from basstler.orchestration.locations import OrchestrationLocation
from basstler.orchestration.standing.board_answers import BoardAnswer, BoardReading
from basstler.orchestration.standing.judgement import (
    MissingFact,
    ReadingLimits,
    SessionStanding,
    StandingState,
)
from basstler.orchestration.standing.session_list import (
    SessionListArguments,
    SessionListPage,
)
from basstler.render_common import TemplatePage
from basstler.session_tool import ArtifactTool, CloudSessionTool

# %% what the sessions were read from


@dataclass(frozen=True, kw_only=True)
class SessionListReading:
    """
    A page of the list of sessions, with how and when it was read.
    """

    arguments: SessionListArguments
    """
    What it was asked for by.
    """

    page: SessionListPage
    """
    The page.
    """

    read_at: datetime
    """
    When it was read.
    """


# %% the report


@dataclass(frozen=True, kw_only=True)
class StandingReport(TemplatePage):
    """
    Where an orchestrator's sessions stand and which answers it has not handled.
    """

    now: datetime
    """
    When it was made.
    """

    limits: ReadingLimits
    """
    How old a fact may be before it no longer counts.
    """

    session_list: SessionListReading | None
    """
    The last page read of the list of sessions, ``None`` when it was never read.
    """

    sessions: tuple[SessionStanding, ...]
    """
    Every session that is not archived.
    """

    sessions_started_since_list: int
    """
    How many sessions were started that no list shows yet.
    """

    boards: tuple[BoardReading, ...]
    """
    The boards read.
    """

    new_answers: tuple[BoardAnswer, ...]
    """
    The answers nobody confirmed as handled.
    """

    quoted_length: int = 120
    """
    How many characters of a text somebody else wrote are printed.
    """

    @classproperty
    def template(cls) -> str:
        return OrchestrationLocation.STANDING_TEMPLATE.name

    @property
    def needs_list(self) -> bool:
        """
        Whether the list of sessions was never read.
        """
        return self.session_list is None

    @property
    def next_page_identifier(self) -> str | None:
        """
        The id the list's next page is asked for by, ``None`` when none is missing.
        """
        if self.session_list is None or not self.session_list.page.has_more:
            return None
        return self.session_list.page.last_identifier

    def sessions_in(self, *, state: StandingState) -> list[SessionStanding]:
        """
        :param state: A state.
        :return: The sessions in it, the longest there first.
        """
        return sorted(
            (session for session in self.sessions if session.state is state),
            key=lambda session: session.since or self.now,
        )

    def answers_on(self, *, board: str) -> list[BoardAnswer]:
        """
        :param board: A board.
        :return: The new answers on it.
        """
        return [answer for answer in self.new_answers if answer.board == board]

    @property
    def outdated_boards(self) -> list[BoardReading]:
        """
        The boards whose answers have to be read again, or to their last page.
        """
        return [
            board
            for board in self.boards
            if not board.is_complete
            or self.now - board.read_at > self.limits.current_within
        ]

    def quoted(self, *, text: str) -> str:
        """
        :param text: A text somebody else wrote.
        :return: Its beginning in quotation marks, on one line whatever it holds.
        """
        line = " ".join(text.split())
        if len(line) > self.quoted_length:
            line = f"{line[: self.quoted_length]}..."
        return json.dumps(line, ensure_ascii=False)

    @staticmethod
    def printed_time(*, moment: datetime) -> str:
        """
        :param moment: A time.
        :return: It to the minute, in the time zone the whole report uses.
        """
        return f"{moment.astimezone(UTC):%Y-%m-%d %H:%M}"

    @property
    def text(self) -> str:
        """
        The report as printed.
        """
        return self.render_template(
            report=self,
            StandingState=StandingState,
            MissingFact=MissingFact,
            LIST_SESSIONS=CloudSessionTool.LIST_SESSIONS,
            LIST_SESSION_EVENTS=CloudSessionTool.LIST_SESSION_EVENTS,
            LIST_DOCUMENTS=ArtifactTool.LIST_DOCUMENTS,
            OrchestrationCommand=OrchestrationCommand,
        )
