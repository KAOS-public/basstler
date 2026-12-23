"""
Tests for the user's answers an orchestrator has not handled: that none is lost, and
that what could not be read is said.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from basstler.orchestration.standing.exceptions import AnswerNotShown
from basstler.session_tool import ArtifactTool

from basstler_testing.orchestrator_situations import (
    InventedAnswer,
    ListDocumentsStep,
    SimulatedOrchestrator,
)

from .harbour import (
    BOARD,
    FERRY_NAME,
    NOW,
    OTHER_BOARD,
    answers,
    listing,
    minutes_ago,
    new_items,
    tide,
)

GATE_HOURS = InventedAnswer(
    id="gate-hours", version=1, option="Until ten", answered=minutes_ago(50)
)
"""
Another answer of the user.
"""


def read_board(
    orchestrator: SimulatedOrchestrator,
    *,
    documents: list[dict[str, Any]],
    count: int | None = None,
    minutes: float = 0,
    as_file: bool = False,
    content: str | list[dict[str, str]] | None = None,
) -> None:
    """
    Read the board's answers with a result of any form.

    :param orchestrator: Who reads them.
    :param documents: The documents the result shows.
    :param count: How many it claims to hold, ``None`` for as many as it shows.
    :param minutes: How long ago it was read.
    :param as_file: Whether a file was asked for.
    :param content: What the transcript holds in the result's place.
    """
    orchestrator.record_call(
        tool=ArtifactTool.LIST_DOCUMENTS,
        arguments={
            "slug": BOARD,
            "collection": "answers",
            **({"as_file": True} if as_file else {}),
        },
        at=minutes_ago(minutes),
        text=orchestrator.documents_text(documents=documents, count=count),
        content=content,
    )


def printed(orchestrator: SimulatedOrchestrator) -> str:
    """
    :param orchestrator: An orchestrator.
    :return: What the command prints for it, remembering its answers as shown.
    """
    return orchestrator.session.show_standing(now=NOW).text


def reference(orchestrator: SimulatedOrchestrator, *, item_identifier: str) -> str:
    """
    :param orchestrator: An orchestrator.
    :param item_identifier: An item with a new answer.
    :return: What the command prints to confirm that answer by.
    """
    [answer] = [
        answer
        for answer in orchestrator.session.standing(now=NOW).new_answers
        if answer.item_identifier == item_identifier
    ]
    return answer.version.reference


# %% shown and handled


def test_an_answer_is_new_until_it_is_confirmed_handled(
    orchestrator: SimulatedOrchestrator,
):
    """
    Showing an answer does not make it old; only confirming does.
    """
    answers(FERRY_NAME).take(orchestrator=orchestrator)
    first = orchestrator.session.show_standing(now=NOW)
    second = orchestrator.session.show_standing(now=NOW)
    orchestrator.session.confirm_handled(
        board=BOARD, references=(first.new_answers[0].version.reference,)
    )
    third = orchestrator.session.show_standing(now=NOW)

    assert [
        [(answer.item_identifier, answer.shown_before) for answer in report.new_answers]
        for report in (first, second, third)
    ] == [[(FERRY_NAME.id, False)], [(FERRY_NAME.id, True)], []]


def test_confirming_the_version_acted_on_leaves_a_newer_one_new(
    orchestrator: SimulatedOrchestrator,
):
    """
    The user changed the answer, and both versions were printed before the first was
    confirmed.
    """
    answers(FERRY_NAME, at=minutes_ago(9)).take(orchestrator=orchestrator)
    printed(orchestrator)
    acted_on = reference(orchestrator, item_identifier=FERRY_NAME.id)
    changed = InventedAnswer(
        id=FERRY_NAME.id, version=2, option="Heron", answered=minutes_ago(2)
    )
    answers(changed, at=minutes_ago(1)).take(orchestrator=orchestrator)
    printed(orchestrator)

    orchestrator.session.confirm_handled(board=BOARD, references=(acted_on,))

    assert '"Heron"' in printed(orchestrator)


def test_an_answer_deleted_and_given_again_is_new(
    orchestrator: SimulatedOrchestrator,
):
    """
    Its version starts again at the one already handled.
    """
    answers(FERRY_NAME, at=minutes_ago(9)).take(orchestrator=orchestrator)
    printed(orchestrator)
    orchestrator.session.confirm_handled(
        board=BOARD,
        references=(reference(orchestrator, item_identifier=FERRY_NAME.id),),
    )
    answers(at=minutes_ago(5)).take(orchestrator=orchestrator)
    printed(orchestrator)
    given_again = InventedAnswer(
        id=FERRY_NAME.id, version=1, option="Osprey", answered=minutes_ago(2)
    )
    answers(given_again).take(orchestrator=orchestrator)

    assert new_items(orchestrator) == [FERRY_NAME.id]


@pytest.mark.parametrize(
    "unknown", ["ferry-name", "ferry-name:00000000"], ids=["no mark", "wrong mark"]
)
def test_an_answer_never_shown_cannot_be_confirmed(
    unknown: str, orchestrator: SimulatedOrchestrator
):
    """
    Confirming what the command never printed is a mistake, not an answer handled.
    """
    answers(FERRY_NAME).take(orchestrator=orchestrator)
    printed(orchestrator)

    with pytest.raises(AnswerNotShown):
        orchestrator.session.confirm_handled(board=BOARD, references=(unknown,))


def test_an_answer_the_user_took_back_is_no_longer_new(
    orchestrator: SimulatedOrchestrator,
):
    """
    A whole newer reading of the board without the answer means it was deleted.
    """
    answers(FERRY_NAME, at=minutes_ago(5)).take(orchestrator=orchestrator)
    answers().take(orchestrator=orchestrator)

    assert new_items(orchestrator) == []


# %% answers that were not read


def test_an_answer_missing_from_the_page_that_counts_it_is_said(
    orchestrator: SimulatedOrchestrator,
):
    """
    A result cut between two documents looks whole but for the count.
    """
    answers(FERRY_NAME, GATE_HOURS, at=minutes_ago(9)).take(orchestrator=orchestrator)
    read_board(orchestrator, documents=[FERRY_NAME.document], count=2)

    assert new_items(orchestrator) == [FERRY_NAME.id, GATE_HOURS.id]
    assert "1 answer could not be read" in printed(orchestrator)


def test_answers_saved_to_a_file_are_read_from_it(
    orchestrator: SimulatedOrchestrator,
):
    """
    The tool's own words name the file in a block of their own.
    """
    documents = [FERRY_NAME.document, GATE_HOURS.document]
    path = orchestrator.directory / "documents.txt"
    path.write_bytes("\n".join(json.dumps(document) for document in documents).encode())
    summary, *_ = orchestrator.documents_text(documents=[], count=2).splitlines()
    read_board(
        orchestrator,
        documents=[],
        as_file=True,
        content=[
            {"type": "text", "text": summary},
            {
                "type": "text",
                "text": "[Resource from claude-artifacts at artifact-db://x/list] "
                f"Binary content (text/plain, 1KB) saved to {path.as_posix()}",
            },
        ],
    )

    assert new_items(orchestrator) == [FERRY_NAME.id, GATE_HOURS.id]


def test_answers_inside_the_summary_are_read(orchestrator: SimulatedOrchestrator):
    """
    The tool answers an empty board with a list inside its summary, so a list there is
    never passed over.
    """
    read_board(
        orchestrator,
        documents=[],
        content=json.dumps({"docs": [FERRY_NAME.document], "nextCursor": ""}),
    )

    assert new_items(orchestrator) == [FERRY_NAME.id]


def test_answers_saved_to_a_file_nobody_names_are_said_to_be_unread(
    orchestrator: SimulatedOrchestrator,
):
    """
    A page that shows none of the answers it counts is never an empty board.
    """
    read_board(orchestrator, documents=[], count=2, as_file=True)

    assert "2 answers could not be read" in printed(orchestrator)


@pytest.mark.parametrize("next_cursor", ["", "page-2"], ids=["last page", "pages left"])
def test_a_board_is_read_again_only_while_pages_are_left(
    next_cursor: str, orchestrator: SimulatedOrchestrator
):
    """
    An empty cursor marks the last page, and any other one says answers are missing.
    """
    ListDocumentsStep(
        kind="list_documents",
        at=NOW,
        board=BOARD,
        documents=[FERRY_NAME],
        next_cursor=next_cursor,
    ).take(orchestrator=orchestrator)

    assert ("not to the last page" in printed(orchestrator)) == bool(next_cursor)


def test_an_orchestrator_that_read_no_board_is_told_so(
    orchestrator: SimulatedOrchestrator,
):
    """
    No answers read is not the same as no answers given.
    """
    listing(tide()).take(orchestrator=orchestrator)

    assert "No board's answers were read" in printed(orchestrator)


# %% answers of an unusual form


def test_a_long_note_is_printed_whole(orchestrator: SimulatedOrchestrator):
    """
    The end of a note can turn its meaning around.
    """
    note = "Go on, but only for the harbour side. " * 20 + "Never delete the old quay."
    answers(
        InventedAnswer(
            id="quay", version=1, option="Yes", note=note, answered=minutes_ago(5)
        )
    ).take(orchestrator=orchestrator)

    assert note in printed(orchestrator)


@pytest.mark.parametrize(
    "data",
    [
        {"choice": "Heron", "text": "as we said"},
        {"option": ["Heron", "Osprey"]},
        {"option": "Heron", "note": "", "deadline": "Friday"},
        "Heron",
    ],
    ids=["other fields", "a list", "one more field", "text"],
)
def test_an_answer_of_another_form_is_printed_as_it_is(
    data: object, orchestrator: SimulatedOrchestrator
):
    """
    The orchestrator reads what the command cannot, and the other answers still count.
    """
    read_board(
        orchestrator,
        documents=[{"id": "ferry", "version": 1, "data": data}, GATE_HOURS.document],
    )

    text = printed(orchestrator)
    assert "in a form this command does not know" in text
    assert "Heron" in text
    assert new_items(orchestrator) == ["ferry", GATE_HOURS.id]


def test_an_answer_without_a_note_counts_as_any_other(
    orchestrator: SimulatedOrchestrator,
):
    """
    A note that is ``null`` is no note.
    """
    read_board(
        orchestrator,
        documents=[
            {"id": "ferry", "version": 1, "data": {"option": "A", "note": None}}
        ],
    )

    assert new_items(orchestrator) == ["ferry"]
    assert "does not know" not in printed(orchestrator)


def test_an_answer_too_large_to_be_listed_is_named_as_such(
    orchestrator: SimulatedOrchestrator,
):
    """
    The tool leaves such an answer's data out.
    """
    read_board(
        orchestrator, documents=[{"id": "ferry", "version": 1, "tooLarge": True}]
    )

    assert "too large to be listed" in printed(orchestrator)


# %% the boards that are the orchestrator's


def test_a_board_that_is_not_the_orchestrator_s_is_only_named(
    orchestrator: SimulatedOrchestrator,
):
    """
    Once the orchestrator said which boards are its own, answers on others are counted
    and never asked for again.
    """
    answers(FERRY_NAME).take(orchestrator=orchestrator)
    ListDocumentsStep(
        kind="list_documents",
        at=minutes_ago(300),
        board=OTHER_BOARD,
        documents=[GATE_HOURS],
    ).take(orchestrator=orchestrator)
    orchestrator.session.watch(boards=(BOARD,))

    assert new_items(orchestrator) == [FERRY_NAME.id]
    text = printed(orchestrator)
    assert f"Read once, not watched: {OTHER_BOARD} (1 unhandled answer)" in text
    assert "read them again" not in text


def test_a_watched_board_that_was_never_read_is_named(
    orchestrator: SimulatedOrchestrator,
):
    """
    The orchestrator said the board is its own but read no answer on it.
    """
    orchestrator.session.watch(boards=(BOARD,))

    assert f"Answers on {BOARD} were never read" in printed(orchestrator)


def test_a_damaged_memory_shows_every_answer_again(
    orchestrator: SimulatedOrchestrator,
):
    """
    Repeating an answer is better than losing one, and better than stopping.
    """
    answers(FERRY_NAME).take(orchestrator=orchestrator)
    printed(orchestrator)
    path = orchestrator.session.memory_file.path
    path.write_bytes(path.read_bytes()[:20])

    assert "memory of handled answers" in printed(orchestrator)
    assert new_items(orchestrator) == [FERRY_NAME.id]
