"""
Tests for :mod:`basstler.orchestration.inbox.inbox`: what several boards together ask of
the person, and what stands still for another reason.
"""

from __future__ import annotations

from datetime import date

from basstler.orchestration.inbox.inbox import Inbox
from basstler.orchestration.inbox.matter import Asked, Matter, NextToAct


def matter_titled(*, inbox: Inbox, title: str) -> Matter:
    """
    :param inbox: The inbox to look in.
    :param title: A matter's title.
    :return: The one matter of that title.
    """
    [matter] = [matter for matter in inbox.matters if matter.title == title]
    return matter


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
        matter.title: {row.board_title for row in matter.rows}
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
    What waits behind the person's own review is not listed a second time here.
    """
    assert {work.title: work.next_to_act for work in sample_inbox.standing} == {
        "Split the start of work into two skills": NextToAct.NOBODY,
        "Propose a plan change as a form that names each edit": NextToAct.NOBODY,
        "Say on the plan’s issue what a save changed": NextToAct.SOMETHING_ELSE,
        "The port of the goals experiment to main": NextToAct.SOMETHING_ELSE,
        "A first list of what reviews keep asking for": NextToAct.SOMETHING_ELSE,
    }


def test_a_hold_whose_board_names_no_one_is_shown_as_not_known(awkward_inbox: Inbox):
    """
    Today's rows do not say whether a session works on a hold, and nor does the inbox; a
    waiting step with nothing left before it is one of these.
    """
    assert {work.title: work.next_to_act for work in awkward_inbox.standing} == {
        "A hold nobody explains": NextToAct.NOT_KNOWN,
        "After what is finished": NextToAct.NOT_KNOWN,
    }


def test_work_that_moves_is_counted_and_not_called_stuck(sample_inbox: Inbox):
    """
    The five running rows are neither asked nor stuck.
    """
    assert len(sample_inbox.moving) == 5
