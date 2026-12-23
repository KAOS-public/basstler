"""
The boards the inbox's tests read.
"""

from __future__ import annotations

from datetime import date

import pytest

from basstler.orchestration.inbox.board_reading import Board, BoardExport
from basstler.orchestration.inbox.inbox import Inbox
from basstler.orchestration.inbox.urgency import UrgencyRule
from basstler_testing.constants.paths import DatasetLocation

SAMPLE_DAY = date(2026, 12, 23)
"""
The day the sample boards are read on.
"""


@pytest.fixture
def sample_boards() -> tuple[Board, ...]:
    """
    :return: The seven sample boards.
    """
    return BoardExport(folders=(DatasetLocation.ORCHESTRATOR_BOARDS,)).boards()


@pytest.fixture
def sample_inbox(sample_boards: tuple[Board, ...]) -> Inbox:
    """
    :return: The inbox of the seven sample boards.
    """
    return Inbox.from_boards(boards=sample_boards, rule=UrgencyRule(), today=SAMPLE_DAY)


@pytest.fixture
def awkward_boards() -> tuple[Board, ...]:
    """
    :return: The two boards holding rows of every shape.
    """
    return BoardExport(folders=(DatasetLocation.AWKWARD_ORCHESTRATOR_BOARDS,)).boards()


@pytest.fixture
def awkward_inbox(awkward_boards: tuple[Board, ...]) -> Inbox:
    """
    :return: The inbox of the two boards holding rows of every shape.
    """
    return Inbox.from_boards(
        boards=awkward_boards, rule=UrgencyRule(), today=SAMPLE_DAY
    )


@pytest.fixture
def stacked_inbox() -> Inbox:
    """
    :return: The inbox of the board whose held work waits for other work.
    """
    return Inbox.from_boards(
        boards=BoardExport(
            folders=(DatasetLocation.STACKED_ORCHESTRATOR_BOARDS,)
        ).boards(),
        rule=UrgencyRule(),
        today=SAMPLE_DAY,
    )
