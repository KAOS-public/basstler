"""
Tests for the inbox's page and the command that writes it.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from cyclopts import ValidationError

from basstler.orchestration.command_line import (
    OrchestrationExitCode,
    orchestration_app,
    print_inbox,
)
from basstler.orchestration.command_names import OrchestrationCommand
from basstler.orchestration.inbox.board_reading import BoardExport
from basstler.orchestration.inbox.board_rows import ItemKind
from basstler.orchestration.inbox.inbox import Inbox
from basstler.orchestration.inbox.matter import Asked, Matter
from basstler.orchestration.inbox.page import InboxCard, InboxPage, OrderKnowledge
from basstler.orchestration.inbox.urgency import UrgencyRule
from basstler.text_file import TextFile
from basstler_testing.constants.paths import DatasetLocation

from .conftest import SAMPLE_DAY, BoardCase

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


@pytest.mark.parametrize(
    ("changed_lines", "time_to_answer"),
    [(250, "10 min"), (1490, "60 min"), (2209, "1 h 30 min"), (8565, "5 h 45 min")],
)
def test_a_long_review_s_time_stays_close_to_the_reading_speed(
    changed_lines: int, time_to_answer: str
):
    """
    A time over an hour is rounded up to five minutes, not to whole hours.
    """
    matter = Matter(title="A review", kind=ItemKind.REVIEW, changed_lines=changed_lines)

    card = InboxCard(
        matter=matter,
        minutes=UrgencyRule().minutes_to_answer(matter=matter),
        longest_sitting_minutes=60,
    )

    assert card.time_to_answer == time_to_answer


@pytest.mark.parametrize(
    ("url", "page_number"),
    [
        ("https://github.com/octocat/hello/pull/12/files", "#12"),
        ("https://github.com/octocat/hello/issues/7#issuecomment-1", "#7"),
        ("https://example.org/pages/12", ""),
        (None, ""),
    ],
)
def test_the_number_of_a_pull_request_or_issue_comes_from_its_address(
    url: str | None, page_number: str
):
    """
    Any other page has no number.
    """
    assert Matter(title="A question", url=url).page_number == page_number


def test_the_page_says_how_much_of_its_order_rests_on_known_facts(
    stacked_inbox: Inbox, sample_inbox: Inbox
):
    """
    An order most of which is not known is not presented as a ranking, and one of which
    everything is known needs no such line.
    """
    knowledge = InboxPage(inbox=stacked_inbox).knowledge

    assert (knowledge.ranked_count, knowledge.matter_count) == (1, 3)
    assert not knowledge.is_complete
    assert "For 1 of 3" in InboxPage(inbox=stacked_inbox).html
    assert InboxPage(inbox=sample_inbox).knowledge.is_complete
    assert 'id="known"' not in InboxPage(inbox=sample_inbox).html


def test_what_an_order_rests_on_is_counted_fact_by_fact():
    """
    A size counts for reviews alone, and a day only when the board gives it.
    """
    day = Asked(day=SAMPLE_DAY)
    matters = (
        Matter(title="A", kind=ItemKind.REVIEW, changed_lines=5, asked=day),
        Matter(title="B", kind=ItemKind.REVIEW, held=frozenset()),
        Matter(
            title="C",
            kind=ItemKind.DECISION,
            asked=Asked(day=SAMPLE_DAY, is_known=False),
        ),
    )

    knowledge = OrderKnowledge(matters=matters)

    assert knowledge.ranked_count == 2
    assert knowledge.known_held_count == 1
    assert knowledge.known_day_count == 1
    assert (knowledge.sized_review_count, knowledge.review_count) == (1, 2)


@pytest.mark.parametrize(
    ("matter", "time_shown"),
    [
        (Matter(title="A", kind=ItemKind.REVIEW), "size not known"),
        (Matter(title="A", kind=ItemKind.REVIEW, changed_lines=50), "2 min"),
        (Matter(title="A", kind=ItemKind.DECISION), "1 min to read"),
        (Matter(title="A", kind=ItemKind.DECISION, trial_minutes=4), "5 min"),
        (Matter(title="A"), "time not known"),
    ],
)
def test_a_time_is_shown_only_where_it_is_known(matter: Matter, time_shown: str):
    """
    The time assumed for a review without a size is never shown as its time.
    """
    card = InboxCard(
        matter=matter,
        minutes=UrgencyRule().minutes_to_answer(matter=matter),
        longest_sitting_minutes=60,
    )

    assert card.time_shown == time_shown


def test_the_count_shown_is_the_count_the_rule_uses(sample_inbox: Inbox):
    """
    A question nothing else waits for counts as one, and the page says one.
    """
    page = InboxPage(inbox=sample_inbox).html
    alone = [matter for matter in sample_inbox.matters if matter.held_count == 1]

    assert page.count("1 thing waits for this") == len(alone)


def test_the_page_does_not_say_that_nothing_is_asked_when_it_cannot_know():
    """
    Items that could not be read may need the person, and the page says so at the top.
    """
    page = InboxPage(inbox=BoardCase.UNREADABLE_ITEMS.inbox())

    assert page.inbox.unknown_count == 3
    assert "Nothing needs you." not in page.html
    assert "Nothing that could be read needs you." in page.html


def test_rows_of_a_new_kind_are_named_on_the_page():
    """
    The person is sent to the board for what the page does not understand.
    """
    inbox = BoardCase.NEW_KINDS.inbox()
    page = InboxPage(inbox=inbox).html

    assert "Not understood, open the board" in page
    for matter in inbox.not_understood:
        assert matter.title in page
        assert matter.note in page


def test_a_page_whose_every_item_was_read_makes_no_reservation(sample_inbox: Inbox):
    """
    The line about what could not be read is there only when something could not.
    """
    page = InboxPage(inbox=sample_inbox)

    assert page.inbox.unknown_count == 0
    assert "Nothing needs you." in page.html


def test_each_different_recommendation_is_shown_with_its_board():
    """
    Both recommendations and both notes are in the open, each under its own boards.
    """
    page = InboxPage(inbox=BoardCase.RECOMMENDING_DIFFERENTLY.inbox()).html

    assert "One and Three" in page
    for shown in (
        "Every check passes.",
        "The audit found a leak.",
        "Wait for the audit",
    ):
        assert shown in page


# %% the command


def test_the_command_writes_the_page_and_names_what_it_left_out(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    """
    The command's output says what it could not use, beside the page it wrote.
    """
    output = tmp_path / "inbox.html"

    status = print_inbox(
        DatasetLocation.AWKWARD_ORCHESTRATOR_BOARDS,
        output=output,
        today=SAMPLE_DAY,
        sizes_from_github=False,
    )

    boards = BoardExport(
        folders=(DatasetLocation.AWKWARD_ORCHESTRATOR_BOARDS,)
    ).boards()
    inbox = Inbox.from_boards(boards=boards, rule=UrgencyRule(), today=SAMPLE_DAY)
    printed = capsys.readouterr().out
    assert status is OrchestrationExitCode.SUCCESS
    assert TextFile(path=output).read() == InboxPage(inbox=inbox).html
    for group in inbox.problem_groups:
        assert str(group) in printed


def test_the_command_prints_one_line_for_each_cause(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    """
    Single rows are printed only when asked for.
    """
    folder = DatasetLocation.ORCHESTRATOR_BOARD_CASES / BoardCase.REPEATED_FAULTS
    output = tmp_path / "inbox.html"
    [board] = BoardCase.REPEATED_FAULTS.boards()

    print_inbox(folder, output=output, today=SAMPLE_DAY, sizes_from_github=False)
    brief = capsys.readouterr().out.splitlines()
    print_inbox(
        folder, output=output, today=SAMPLE_DAY, details=True, sizes_from_github=False
    )
    detailed = capsys.readouterr().out.splitlines()

    assert len(brief) == 3 + 2
    assert [line for line in detailed if line in map(str, board.problems)] == [
        str(problem) for problem in board.problems
    ]


def test_the_command_does_not_count_nothing_when_it_cannot_know(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    """
    The number printed is a lower bound where items could not be read.
    """
    print_inbox(
        DatasetLocation.ORCHESTRATOR_BOARD_CASES / BoardCase.UNREADABLE_ITEMS,
        output=tmp_path / "inbox.html",
        today=SAMPLE_DAY,
        sizes_from_github=False,
    )

    assert "need you: at least 0" in capsys.readouterr().out


def test_the_command_takes_the_reading_speed_it_is_given(tmp_path: Path):
    """
    A slower reader is shown a longer time for the same review.
    """
    boards = tmp_path / "boards"
    shutil.copytree(DatasetLocation.ORCHESTRATOR_BOARDS / "hooks", boards)
    output = tmp_path / "inbox.html"

    print_inbox(
        boards,
        output=output,
        today=SAMPLE_DAY,
        sizes_from_github=False,
        lines_per_minute=10,
    )

    assert "33 min" in TextFile(path=output).read()


@pytest.mark.parametrize("lines_per_minute", ["0", "-5"])
def test_a_reading_speed_of_nothing_is_refused(tmp_path: Path, lines_per_minute: str):
    """
    A reader who reads no line a minute never answers.
    """
    folder = DatasetLocation.ORCHESTRATOR_BOARDS.as_posix()

    with pytest.raises(ValidationError):
        orchestration_app(
            [
                OrchestrationCommand.INBOX,
                folder,
                "--output",
                (tmp_path / "inbox.html").as_posix(),
                f"--lines-per-minute={lines_per_minute}",
            ],
            exit_on_error=False,
            print_error=False,
        )
