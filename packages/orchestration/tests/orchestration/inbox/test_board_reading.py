"""
Tests for :mod:`basstler.orchestration.inbox.board_reading`: exported boards read row by
row, each row that cannot be used named.
"""

from __future__ import annotations

import shutil
from datetime import date
from pathlib import Path

import pytest

from basstler.orchestration.exceptions import NoBoardFound
from basstler.orchestration.inbox.board_reading import (
    Board,
    BoardCollection,
    BoardExport,
)
from basstler.orchestration.inbox.board_rows import ItemKind
from basstler.orchestration.inbox.row_reading import RowFault, RowProblemGroup
from basstler_testing.constants.paths import DatasetLocation

from .conftest import BoardCase

# %% where the boards are


def test_a_folder_of_boards_gives_each_board_under_its_own_title(
    sample_boards: tuple[Board, ...],
):
    """
    Every folder holding a collection is one board.
    """
    assert {board.heading.title for board in sample_boards} == {
        "Goals",
        "Shared plans",
        "Hooks",
        "Orchestration",
        "Session start",
        "Review triage",
        "Issues and site",
    }


def test_a_board_s_own_folder_can_be_given(tmp_path: Path):
    """
    The folder of one board gives that board alone.
    """
    folder = DatasetLocation.ORCHESTRATOR_BOARDS / "goals"

    boards = BoardExport(folders=(folder,)).boards()

    assert [board.heading.title for board in boards] == ["Goals"]


def test_boards_side_by_side_in_one_folder_are_told_apart_by_their_file_names(
    tmp_path: Path,
):
    """
    A file named after its board and its collection belongs to that board.
    """
    for name in ("goals", "hooks"):
        source = DatasetLocation.ORCHESTRATOR_BOARDS / name
        for collection in (BoardCollection.BOARD, BoardCollection.ITEMS):
            shutil.copy(
                source / f"{collection}.jsonl", tmp_path / f"{name}-{collection}.jsonl"
            )

    boards = BoardExport(folders=(tmp_path,)).boards()

    assert {board.heading.title: len(board.items) for board in boards} == {
        "Goals": 3,
        "Hooks": 3,
    }


def test_a_folder_without_a_board_is_refused(tmp_path: Path):
    """
    A folder holding no collection raises instead of giving an empty inbox.
    """
    with pytest.raises(NoBoardFound):
        BoardExport(folders=(tmp_path,)).boards()


# %% what a row can be read from


def test_rows_are_read_from_lines_and_from_one_document(
    sample_boards: tuple[Board, ...],
):
    """
    A collection exported as ``{"docs": [...]}`` gives its rows as one with a row a line
    does.
    """
    items = {board.heading.title: len(board.items) for board in sample_boards}

    assert items["Review triage"] == 3
    assert items["Goals"] == 3


def test_every_row_that_cannot_be_used_is_named_with_its_fault(
    awkward_boards: tuple[Board, ...],
):
    """
    A row is left out only with a word on which one and why.
    """
    [first] = [board for board in awkward_boards if board.heading.title == "First"]

    assert {
        (problem.address.identifier, problem.fault) for problem in first.problems
    } == {
        ("no-title", RowFault.FIELDS_MISSING),
        ("text-options", RowFault.READ_WITHOUT_FIELDS),
        ("standing", RowFault.READ_WITHOUT_FIELDS),
        ("without-data", RowFault.NO_DATA),
        ("row 8", RowFault.FIELDS_MISSING),
        ("row 9", RowFault.NOT_AN_OBJECT),
        ("way/step 7", RowFault.FIELDS_NOT_UNDERSTOOD),
        ("way/step 8", RowFault.NOT_AN_OBJECT),
        ("way/three", RowFault.UNKNOWN_PREDECESSOR),
    }


def test_a_field_that_cannot_be_read_costs_only_itself(
    awkward_boards: tuple[Board, ...],
):
    """
    A row whose options have another shape is used without them.
    """
    [row] = [
        row
        for board in awkward_boards
        for row in board.items
        if row.identifier == "text-options"
    ]

    assert row.content.title == "Which name?"
    assert row.content.options == ()


def test_an_export_that_stops_before_the_last_row_is_named(
    awkward_boards: tuple[Board, ...],
):
    """
    A page of rows naming a next page is not all of them.
    """
    [second] = [board for board in awkward_boards if board.heading.title == "second"]

    assert [problem.fault for problem in second.problems] == [
        RowFault.MORE_ROWS_NOT_EXPORTED
    ]


def test_a_collection_the_inbox_does_not_read_is_named(
    awkward_boards: tuple[Board, ...],
):
    """
    A file of another collection is listed, so its rows are not missed unawares.
    """
    [first] = [board for board in awkward_boards if board.heading.title == "First"]

    assert [path.name for path in first.unread_files] == ["log.jsonl"]


def test_a_step_may_come_after_one_of_another_map_of_its_board():
    """
    Only a name no map of the board has is reported.
    """
    [board] = BoardExport(
        folders=(DatasetLocation.STACKED_ORCHESTRATOR_BOARDS,)
    ).boards()

    assert [(str(problem.address), problem.names) for problem in board.problems] == [
        ("interface/map/far/video", ("nowhere",))
    ]


def test_a_board_without_items_is_named(tmp_path: Path):
    """
    A board whose items are missing, or a folder without a file, is not one that asks
    nothing.
    """
    folder = tmp_path / "boards"
    shutil.copytree(
        DatasetLocation.ORCHESTRATOR_BOARD_CASES / BoardCase.WITHOUT_ITEMS, folder
    )
    (folder / "nothing-in-it").mkdir()

    boards = BoardExport(folders=(folder,)).boards()

    assert {
        board.heading.title: [problem.fault for problem in board.problems]
        for board in boards
    } == {
        "Described": [RowFault.NO_ITEMS],
        "emptied": [RowFault.NO_ITEMS],
        "nothing-in-it": [RowFault.NO_ITEMS],
    }


def test_work_not_started_is_read_under_both_names_of_its_kind():
    """
    Boards write ``queue``, and their description says ``queued``.
    """
    [board] = BoardCase.QUEUED.boards()

    assert [row.content.kind for row in board.items] == [ItemKind.QUEUE]


def test_a_row_of_a_new_kind_is_read_like_any_other():
    """
    A kind no board had before costs neither the row nor anything on it.
    """
    [board] = BoardCase.NEW_KINDS.boards()
    [row] = [row for row in board.items if row.identifier == "open-link"]

    assert row.content.kind is ItemKind.NOT_KNOWN
    assert (
        row.content.note == "Press the button there, then the work behind it goes on."
    )
    assert board.problems == ()


def test_problems_with_one_cause_on_one_board_are_taken_together():
    """
    Each cause is told once with its count, and a problem alone names its row.
    """
    [board] = BoardCase.REPEATED_FAULTS.boards()

    groups = RowProblemGroup.grouped(problems=board.problems)

    assert [(group.fault, len(group.problems)) for group in groups] == [
        (RowFault.FIELDS_MISSING, 2),
        (RowFault.READ_WITHOUT_FIELDS, 1),
        (RowFault.EMPTY_ANSWER, 4),
    ]
    assert [str(group) for group in groups] == [
        f"only/items: 2 rows {RowFault.FIELDS_MISSING} title",
        str(groups[1].problems[0]),
        f"only/answers: 4 rows {RowFault.EMPTY_ANSWER}",
    ]


def test_boards_whose_folders_have_one_name_are_told_apart():
    """
    The name of a board is its folder's only as long as no other board has it.
    """
    names = [board.heading.name for board in BoardCase.SAME_FOLDER_NAME.boards()]

    assert len(set(names)) == 2


# %% values no board should hold


def test_an_odd_value_costs_no_row():
    """
    Neither a byte-order mark nor a line separator in a title loses a row, and a number
    without end costs only its field.
    """
    [board] = BoardCase.ODD_VALUES.boards()

    assert [row.identifier for row in board.items] == [
        "marked",
        "endless",
        "parted",
        "numbered",
    ]
    assert [(str(problem.address), problem.fault) for problem in board.problems] == [
        ("only/items/endless", RowFault.READ_WITHOUT_FIELDS)
    ]


def test_a_day_written_as_a_number_is_that_day():
    """
    ``20261204`` is a day in December and no count of seconds.
    """
    [board] = BoardCase.ODD_VALUES.boards()
    [asked] = [row.content.asked for row in board.items if row.identifier == "numbered"]

    assert asked.date() == date(2026, 12, 4)


def test_a_file_in_another_encoding_is_named_row_by_row(tmp_path: Path):
    """
    A file that is no UTF-8 is reported like any other text that is no row.
    """
    folder = tmp_path / "board"
    folder.mkdir()
    (folder / "items.jsonl").write_bytes('{"id": "a"}'.encode("utf-16"))

    [board] = BoardExport(folders=(folder,)).boards()

    assert RowFault.NOT_AN_OBJECT in {problem.fault for problem in board.problems}
