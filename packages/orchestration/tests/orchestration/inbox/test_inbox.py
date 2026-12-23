"""
Tests for :mod:`basstler.orchestration.inbox.inbox`: what several boards together ask of
the person, and what stands still for another reason.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date

from basstler.orchestration.inbox.inbox import Inbox
from basstler.orchestration.inbox.matter import Asked, Matter, NextToAct
from basstler.orchestration.inbox.row_reading import RowFault
from basstler.orchestration.inbox.work import WorkPiece

from .conftest import BoardCase


def matter_titled(*, inbox: Inbox, title: str) -> Matter:
    """
    :param inbox: The inbox to look in.
    :param title: A matter's title.
    :return: The one matter of that title.
    """
    [matter] = [matter for matter in inbox.matters if matter.title == title]
    return matter


def titles(*, pieces: Iterable[WorkPiece]) -> set[str]:
    """
    :param pieces: Pieces of work.
    :return: Their titles.
    """
    return {piece.title for piece in pieces}


# %% what needs the person


def test_the_sample_s_matters_come_in_the_order_of_the_stated_rule(
    sample_inbox: Inbox,
):
    """
    The order is the one HYPOTHESIS.md worked out by hand for the first three.
    """
    assert [matter.title for matter in sample_inbox.matters[:3]] == [
        "Move the six goal pull requests onto the port to main?",
        "Must every new plan item say which problem it solves?",
        "What should a session started by another session be told first?",
    ]


def test_a_matter_on_two_boards_appears_once_naming_both(sample_inbox: Inbox):
    """
    Rows of one pull request's review, and rows sharing a matter, are one matter.
    """
    shared = {
        matter.title: {row.board.title for row in matter.rows}
        for matter in sample_inbox.matters
        if len(matter.rows) > 1
    }

    assert len(sample_inbox.matters) == 12
    assert shared == {
        "What should a session started by another session be told first?": {
            "Orchestration",
            "Issues and site",
        },
        "Hooks on Windows need the PATH fix": {"Session start", "Hooks"},
    }


def test_pages_told_apart_only_after_a_question_mark_or_hash_stay_apart():
    """
    ``show?id=1`` and ``show?id=2`` are two pages, and ``#11`` is another one on each
    board.
    """
    assert [matter.title for matter in BoardCase.PAGES_APART.inbox().matters] == [
        "Review the first change",
        "Review the third change",
        "Review the change of the other project",
        "Review the second change",
    ]


def test_boards_that_recommend_differently_are_answered_apart():
    """
    One question stays one matter, and each recommendation keeps its boards.
    """
    [matter] = BoardCase.RECOMMENDING_DIFFERENTLY.inbox().matters

    assert [
        (
            [row.board.title for row in offer.rows],
            [option.text for option in offer.options if option.recommended],
        )
        for offer in matter.offers
    ] == [(["One", "Three"], ["Yes"]), (["Two"], ["Wait for the audit"])]


def test_what_another_board_says_of_the_same_question_is_kept():
    """
    Boards that recommend the same are answered once, with every board's words at hand.
    """
    [matter] = BoardCase.RETOLD.inbox().matters

    assert len(matter.offers) == 1
    assert [(row.title, row.note) for row in matter.retellings] == [
        ("Is the new name right?", "The logo waits for it.")
    ]


def test_a_row_of_a_new_kind_is_kept_apart_until_it_is_answered():
    """
    What the inbox does not understand may need the person, so it is never left out.
    """
    inbox = BoardCase.NEW_KINDS.inbox()

    assert [matter.title for matter in inbox.matters] == ["Keep the name?"]
    assert [matter.title for matter in inbox.not_understood] == [
        "Open the prepared page",
        "A finished change whose page comes next",
    ]
    assert [matter.title for matter in inbox.answered] == ["Open the other page"]
    assert inbox.unknown_count == 2


def test_what_waits_for_a_row_of_a_new_kind_is_counted_behind_it():
    """
    The board's map says what the row holds up, whatever its kind.
    """
    first, _ = BoardCase.NEW_KINDS.inbox().not_understood

    assert titles(pieces=first.held) == {"The finished change"}


def test_work_on_hold_that_a_map_gives_to_the_person_needs_them():
    """
    Its reason to stand still is the person, so it is asked and not listed as stuck.
    """
    inbox = BoardCase.HELD_FOR_THE_PERSON.inbox()

    [matter] = inbox.matters
    assert matter.title == "The shared part, yours to offer"
    assert matter.note == "Nobody else may offer it."
    assert titles(pieces=matter.held) == {"Use the shared part"}
    assert inbox.standing == ()


# %% what was answered


def test_an_answer_belongs_to_its_own_board_alone():
    """
    A board of the same folder name keeps its question.
    """
    inbox = BoardCase.SAME_FOLDER_NAME.inbox()

    assert [matter.title for matter in inbox.matters] == ["Keep the second server?"]
    assert [matter.title for matter in inbox.answered] == ["Keep the first server?"]


def test_an_answer_without_content_answers_nothing():
    """
    The question stays open, and the empty answer is named.
    """
    inbox = BoardCase.ANSWERS.inbox()

    assert matter_titled(inbox=inbox, title="Is the answer empty?")
    assert [(str(problem.address), problem.fault) for problem in inbox.problems] == [
        ("one/answers/emptied", RowFault.EMPTY_ANSWER)
    ]


def test_an_answer_is_the_text_of_its_option_with_the_note():
    """
    An option the question does not offer is shown by its key.
    """
    inbox = BoardCase.ANSWER_SHAPES.inbox()

    assert {
        matter.title: row.answer for matter in inbox.answered for row in matter.rows
    } == {
        "A chosen answer": "Yes",
        "A chosen answer with a remark": "No: Only after Friday.",
        "An answer written instead": "Ask again next week.",
        "An answer the question no longer offers": "later",
        "A reviewed pull request": "ok",
    }
    assert [matter.title for matter in inbox.matters] == ["Neither chosen nor written"]


def test_a_question_answered_on_one_board_stays_open_for_the_other():
    """
    The matter says which board has the answer, and is answered for the other alone.
    """
    matter = matter_titled(inbox=BoardCase.ANSWERS.inbox(), title="Publish on Friday?")

    assert {row.board.title: row.answer for row in matter.rows} == {
        "One": "Yes",
        "Two": "",
    }
    assert [row.board.title for offer in matter.offers for row in offer.rows] == ["Two"]


def test_an_answered_question_no_longer_needs_the_person(awkward_inbox: Inbox):
    """
    A question with an answer is counted as answered, not asked again.
    """
    assert "A question the person already answered" not in {
        matter.title for matter in awkward_inbox.matters
    }
    assert [matter.title for matter in awkward_inbox.answered] == [
        "A question the person already answered"
    ]


def test_a_step_only_the_map_gives_to_the_person_needs_them_too(awkward_inbox: Inbox):
    """
    A map step waiting for the person is shown although no row asks for it.
    """
    matter = matter_titled(inbox=awkward_inbox, title="Say whether the name stays")

    assert matter.kind is None
    assert matter.note == "Only the map says so."


# %% what an answer holds up


def test_all_that_waits_behind_a_review_is_one_number(sample_inbox: Inbox):
    """
    What waits for the review through other pull requests counts with what waits for it
    at once.
    """
    review = matter_titled(
        inbox=sample_inbox, title="Prove that moved code was only moved"
    )

    assert len(review.held) == 31


def test_what_is_finished_holds_nothing_up(awkward_inbox: Inbox):
    """
    A step after a finished one does not wait for what came before that.
    """
    review = matter_titled(inbox=awkward_inbox, title="Review the reader")

    assert {piece.title for piece in review.held} == {
        "Review the reader",
        "Build on the reader",
        "Build on that",
    }


def test_what_waits_for_a_row_on_no_map_is_not_known(awkward_inbox: Inbox):
    """
    A question no map places says so instead of claiming it holds nothing up.
    """
    assert matter_titled(inbox=awkward_inbox, title="Which name?").held is None


def test_what_waits_for_the_same_page_on_another_board_counts_too():
    """
    A review named like its own step still holds up what other maps place behind its
    page, and a question about that page does not.
    """
    inbox = BoardCase.ON_TWO_BOARDS.inbox()

    assert titles(pieces=matter_titled(inbox=inbox, title="Review the base").held) == {
        "Review the base",
        "Build on the base",
        "Part 2",
        "Part 3",
        "Part 4",
    }


# %% when it was asked


def test_the_day_a_row_changed_is_the_least_a_matter_waited(awkward_inbox: Inbox):
    """
    Without the day it was asked, the last change of its oldest row is a lower bound.
    """
    review = matter_titled(inbox=awkward_inbox, title="Review the reader")

    assert review.asked == Asked(day=date(2026, 12, 20), is_known=False)


def test_a_row_without_any_date_has_no_waiting_time(awkward_inbox: Inbox):
    """
    A row that says neither when it was asked nor when it changed makes no claim.
    """
    matter = matter_titled(
        inbox=awkward_inbox, title="A <b>question</b> with a script for a link"
    )

    assert matter.asked is None


def test_a_length_one_board_gives_is_used_for_the_matter_of_both(awkward_inbox: Inbox):
    """
    Two boards' rows of one matter complete each other.
    """
    assert (
        matter_titled(inbox=awkward_inbox, title="Review the reader").changed_lines
        == 100
    )


# %% what stands still for another reason


def test_work_that_stands_still_says_who_has_to_act(sample_inbox: Inbox):
    """
    What waits behind the person's own review, or behind other held work on another
    board, is not listed a second time here.
    """
    assert {work.title: work.next_to_act for work in sample_inbox.standing} == {
        "Split the start of work into two skills": NextToAct.NOBODY,
        "Propose a plan change as a form that names each edit": NextToAct.NOBODY,
        "The port of the goals experiment to main": NextToAct.SOMETHING_ELSE,
        "A first list of what reviews keep asking for": NextToAct.SOMETHING_ELSE,
    }


def test_held_work_is_counted_behind_what_another_board_holds(sample_inbox: Inbox):
    """
    A wait is followed to the board that holds its end.
    """
    [plan_change] = [
        work
        for work in sample_inbox.standing
        if work.title == "Propose a plan change as a form that names each edit"
    ]

    assert titles(pieces=plan_change.held) == {
        "Say on the plan’s issue what a save changed"
    }


def test_a_hold_whose_board_names_no_one_is_shown_as_not_known(awkward_inbox: Inbox):
    """
    Today's rows do not say whether a session works on a hold, and nor does the inbox.
    """
    assert {work.title: work.next_to_act for work in awkward_inbox.standing} == {
        "A hold nobody explains": NextToAct.NOT_KNOWN,
    }


def test_work_that_moves_is_counted_and_not_called_stuck(sample_inbox: Inbox):
    """
    The five running rows are neither asked nor stuck.
    """
    assert len(sample_inbox.moving) == 5


# %% where a wait ends


def test_only_the_ends_nobody_moves_are_stuck_each_with_what_waits_behind(
    stacked_inbox: Inbox,
):
    """
    Work held by other held work is counted behind it, and a step that is only later is
    not stuck unless held work waits for it.
    """
    assert {
        work.title: (work.next_to_act, titles(pieces=work.held))
        for work in stacked_inbox.standing
    } == {
        "Choose a licence scanner": (NextToAct.NOT_KNOWN, {"List the licences"}),
        "Write the release notes": (NextToAct.NOT_BEGUN, {"Publish the package"}),
        "Send the announcement": (NextToAct.NOT_KNOWN, set()),
    }


def test_held_work_nobody_works_on_is_stuck_although_it_waits_for_a_review_too():
    """
    A review alone would not set it going, so it is listed beside the review's count.
    """
    inbox = BoardCase.TWO_REASONS.inbox()

    assert {work.title: work.next_to_act for work in inbox.standing} == {
        "Second piece": NextToAct.NOBODY
    }


def test_held_work_behind_a_matter_keeps_its_own_reason():
    """
    What a board says of held work is not lost where the work is only counted.
    """
    [review] = BoardCase.TWO_REASONS.inbox().matters

    assert {piece.title: piece.note for piece in review.held} == {
        "Review the base": "",
        "Second piece": "It conflicts with main.",
        "Third piece": "It also fails one check.",
    }


def test_a_step_is_named_although_another_item_of_its_page_is_done():
    """
    A finished item finishes the step of its name, not every step about its page.
    """
    inbox = BoardCase.DONE_ON_THE_SAME_PAGE.inbox()

    assert [matter.title for matter in inbox.matters] == ["Tell the users"]


def test_a_step_whose_item_is_done_holds_nothing_up(stacked_inbox: Inbox):
    """
    An item says more recently than a map what is finished.
    """
    assert "Draft the announcement" not in {
        work.title for work in (*stacked_inbox.standing, *stacked_inbox.later)
    }


def test_a_stack_that_ends_at_a_review_belongs_to_the_review(stacked_inbox: Inbox):
    """
    Every pull request of the stack waits for the review, also those another map of the
    board places.
    """
    review = matter_titled(inbox=stacked_inbox, title="Review the parser")

    assert titles(pieces=review.held) == {
        "Review the parser",
        "Name the line in each error",
        "Shorten the messages",
        "Colour the messages",
    }


def test_what_waits_for_running_work_moves_with_it(stacked_inbox: Inbox):
    """
    Held work whose wait ends at running work is counted behind that work.
    """
    [running] = stacked_inbox.moving

    assert running.title == "Speed up the checks"
    assert titles(pieces=running.held) == {"Cache the checks", "Measure the checks"}


def test_what_waits_for_an_answered_question_is_counted_behind_it(
    stacked_inbox: Inbox,
):
    """
    A question answered but still listed keeps what its board says waits for it.
    """
    [answered] = stacked_inbox.answered

    assert answered.title == "Keep the old flag?"
    assert titles(pieces=answered.held) == {"Drop the old flag"}


def test_a_step_not_begun_that_holds_nothing_up_is_only_later(stacked_inbox: Inbox):
    """
    What is neither asked, stuck, moving nor behind one of these is still named.
    """
    assert titles(pieces=stacked_inbox.later) == {
        "Write a tutorial",
        "Film the tutorial",
    }


# %% what could be ranked


def test_a_question_without_length_or_count_could_not_be_ranked(stacked_inbox: Inbox):
    """
    Only the review, whose map says what waits for it, has a place that means something.
    """
    assert [matter.title for matter in stacked_inbox.matters if matter.is_ranked] == [
        "Review the parser"
    ]


# %% what a row links to


def test_a_row_s_links_are_shown_without_its_own_page(stacked_inbox: Inbox):
    """
    A link to the page the row is about already says nothing new.
    """
    review = matter_titled(inbox=stacked_inbox, title="Review the parser")

    assert [link.title for link in review.links] == ["The design"]
