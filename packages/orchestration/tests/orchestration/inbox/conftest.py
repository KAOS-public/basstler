"""
The boards the inbox's tests read.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum

import pytest

from basstler.orchestration.inbox.board_reading import Board, BoardExport
from basstler.orchestration.inbox.inbox import Inbox
from basstler.orchestration.inbox.urgency import UrgencyRule
from basstler_testing.constants.paths import DatasetLocation

SAMPLE_DAY = date(2026, 12, 23)
"""
The day the sample boards are read on.
"""

# %% small groups of boards


class BoardCase(StrEnum):
    """
    The folders of small boards, each holding one thing the inbox has to cope with.
    """

    UNREADABLE_ITEMS = "unreadable-items"
    """
    A board none of whose items can be used.
    """

    WITHOUT_ITEMS = "without-items"
    """
    A board without a file of items, and one whose file is empty.
    """

    QUEUED = "queued"
    """
    Work not started, under the other name of its kind.
    """

    PAGES_APART = "pages-apart"
    """
    Pages whose addresses differ only after a ``?`` or ``#``.
    """

    RECOMMENDING_DIFFERENTLY = "recommending-differently"
    """
    One question on three boards, one of which recommends another answer.
    """

    RETOLD = "retold"
    """
    One question on two boards, in other words but with the same recommendation.
    """

    SAME_FOLDER_NAME = "same-folder-name"
    """
    Two boards whose folders have the same name, one with an answer.
    """

    ANSWERS = "answers"
    """
    An answer without content, and a question answered on one of its two boards.
    """

    ON_TWO_BOARDS = "on-two-boards"
    """
    A pull request with a review on one board and followers on the maps of two.
    """

    TWO_REASONS = "two-reasons"
    """
    Held work that waits for a review and has a reason of its own besides.
    """

    ODD_VALUES = "odd-values"
    """
    A byte-order mark, an endless trial, a line separator and a day as a number.
    """

    DONE_ON_THE_SAME_PAGE = "done-on-the-same-page"
    """
    Steps about a page whose own item is finished.
    """

    ANSWER_SHAPES = "answer-shapes"
    """
    Answers holding an option, a note, both, or neither.
    """

    NEW_KINDS = "new-kinds"
    """
    Items of kinds the inbox does not know, one of them answered.
    """

    REPEATED_FAULTS = "repeated-faults"
    """
    A board on which one fault occurs in several rows.
    """

    HELD_FOR_THE_PERSON = "held-for-the-person"
    """
    Work on hold, and running work, that the map gives to the person.
    """

    SIZES = "sizes"
    """
    Reviews on two boards, one of which has its size on its board.
    """

    def boards(self) -> tuple[Board, ...]:
        """
        :return: The boards of the case.
        """
        return BoardExport(
            folders=(DatasetLocation.ORCHESTRATOR_BOARD_CASES / self,)
        ).boards()

    def inbox(self) -> Inbox:
        """
        :return: The inbox of the case's boards.
        """
        return Inbox.from_boards(
            boards=self.boards(), rule=UrgencyRule(), today=SAMPLE_DAY
        )


# %% the larger boards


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
