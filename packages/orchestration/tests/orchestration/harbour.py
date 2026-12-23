"""
The invented harbour whose sessions and boards the tests of an orchestrator's standing
share.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from basstler.orchestration.standing.sessions.judgement import StandingState

from basstler_testing.orchestrator_situations import (
    InventedAnswer,
    InventedEvent,
    InventedSession,
    ListDocumentsStep,
    ListEventsStep,
    ListSessionsStep,
    SimulatedOrchestrator,
)

NOW = datetime(2027, 3, 1, 12, tzinfo=UTC)
"""
When the situations built here are judged.
"""

BOARD = "11111111-2222-4333-8444-555555555555"
"""
A board the user answers on.
"""

OTHER_BOARD = "99999999-2222-4333-8444-555555555555"
"""
A board of somebody else.
"""

TIDE = "session_01tide"
"""
The session most tests are about.
"""


def minutes_ago(minutes: float) -> datetime:
    """
    :param minutes: A number of minutes.
    :return: The moment that long before :data:`NOW`.
    """
    return NOW - timedelta(minutes=minutes)


def tide(**changes: Any) -> InventedSession:
    """
    :param changes: What differs from a session that runs.
    :return: The session :data:`TIDE`.
    """
    row = {
        "id": TIDE,
        "title": "Harbour: tide table",
        "status": "RUNNING",
        "bucket": "WORKING",
        "created": minutes_ago(180),
        "updated": minutes_ago(5),
    }
    return InventedSession(**{**row, **changes})


FERRY_NAME = InventedAnswer(
    id="ferry-name", version=1, option="Osprey", answered=minutes_ago(60)
)
"""
An answer of the user.
"""


def listing(
    *sessions: InventedSession, at: datetime = NOW, has_more: bool = False
) -> ListSessionsStep:
    """
    :param sessions: The sessions listed.
    :param at: When the list arrived.
    :param has_more: Whether it has further pages.
    :return: The step of listing them.
    """
    return ListSessionsStep(
        kind="list_sessions", at=at, sessions=list(sessions), has_more=has_more
    )


def events(*happened: InventedEvent, at: datetime = NOW) -> ListEventsStep:
    """
    :param happened: The events of :data:`TIDE`, oldest first.
    :param at: When they were read.
    :return: The step of reading them.
    """
    return ListEventsStep(
        kind="list_events", at=at, session=TIDE, events=list(happened)
    )


def answers(*documents: InventedAnswer, at: datetime = NOW) -> ListDocumentsStep:
    """
    :param documents: The answers on the board.
    :param at: When they arrived.
    :return: The step of reading them.
    """
    return ListDocumentsStep(
        kind="list_documents", at=at, board=BOARD, documents=list(documents)
    )


def states(orchestrator: SimulatedOrchestrator) -> dict[str, StandingState]:
    """
    :param orchestrator: An orchestrator.
    :return: The state of each of its open sessions at :data:`NOW`.
    """
    return {
        standing.session_identifier: standing.state
        for standing in orchestrator.session.standing(now=NOW).sessions
    }


def new_items(orchestrator: SimulatedOrchestrator) -> list[str]:
    """
    :param orchestrator: An orchestrator.
    :return: The board's items whose answers it has not handled.
    """
    return [
        answer.item_identifier
        for answer in orchestrator.session.standing(now=NOW).new_answers
    ]
