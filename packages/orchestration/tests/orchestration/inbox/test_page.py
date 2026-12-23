"""
Tests for the inbox's page and the command that writes it.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from basstler.orchestration.command_line import OrchestrationExitCode, print_inbox
from basstler.orchestration.inbox.board_reading import BoardExport
from basstler.orchestration.inbox.inbox import Inbox
from basstler.orchestration.inbox.page import InboxPage
from basstler.orchestration.inbox.urgency import UrgencyRule
from basstler.text_file import TextFile
from basstler_testing.constants.paths import DatasetLocation

from .conftest import SAMPLE_DAY

# %% the page


def test_the_page_shows_every_matter_and_everything_stuck(sample_inbox: Inbox):
    """
    Each title is on the page, whatever a script shows of it at a time.
    """
    page = InboxPage(inbox=sample_inbox).html

    for shown in (*sample_inbox.matters, *sample_inbox.standing):
        assert shown.title in page


def test_the_page_loads_nothing_from_elsewhere(sample_inbox: Inbox):
    """
    The page is one file: no script, style or picture has an address.
    """
    page = InboxPage(inbox=sample_inbox).html

    assert " src=" not in page
    assert "<link" not in page


def test_a_board_s_text_and_address_cannot_become_part_of_the_page(
    awkward_inbox: Inbox,
):
    """
    Markup in a title is shown as text, and an address that is no web address is no
    link.
    """
    page = InboxPage(inbox=awkward_inbox).html

    assert "A <b>question</b>" not in page
    assert "A &lt;b&gt;question&lt;/b&gt;" in page
    assert "javascript:alert" not in page


def test_the_page_names_every_row_it_could_not_use(awkward_inbox: Inbox):
    """
    What was left out is on the page too, where the person looks.
    """
    page = InboxPage(inbox=awkward_inbox).html

    for problem in awkward_inbox.problems:
        assert problem.address.identifier in page


def test_only_a_review_too_long_for_one_sitting_can_be_sent_back_for_smaller_pieces(
    sample_inbox: Inbox,
):
    """
    The two reviews that take over an hour offer it, and no other matter does.
    """
    page = InboxPage(inbox=sample_inbox)

    assert {
        card.matter.title for card in page.cards if card.is_too_long_for_one_sitting
    } == {
        "Prove that moved code was only moved",
        "Refuse an issue that follows none of the repository’s forms",
    }


# %% the command


def test_the_command_writes_the_page_and_names_what_it_left_out(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    """
    The command's output says what it could not use, beside the page it wrote.
    """
    output = tmp_path / "inbox.html"

    status = print_inbox(
        DatasetLocation.AWKWARD_ORCHESTRATOR_BOARDS, output=output, today=SAMPLE_DAY
    )

    boards = BoardExport(
        folders=(DatasetLocation.AWKWARD_ORCHESTRATOR_BOARDS,)
    ).boards()
    inbox = Inbox.from_boards(boards=boards, rule=UrgencyRule(), today=SAMPLE_DAY)
    printed = capsys.readouterr().out
    assert status is OrchestrationExitCode.SUCCESS
    assert TextFile(path=output).read() == InboxPage(inbox=inbox).html
    for problem in inbox.problems:
        assert str(problem) in printed


def test_the_command_takes_the_reading_speed_it_is_given(tmp_path: Path):
    """
    A slower reader is shown a longer time for the same review.
    """
    boards = tmp_path / "boards"
    shutil.copytree(DatasetLocation.ORCHESTRATOR_BOARDS / "hooks", boards)
    output = tmp_path / "inbox.html"

    print_inbox(boards, output=output, today=SAMPLE_DAY, lines_per_minute=10)

    assert "33 min" in TextFile(path=output).read()
