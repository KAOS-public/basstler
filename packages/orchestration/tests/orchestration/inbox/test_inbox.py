"""
Tests for :mod:`basstler.orchestration.inbox.inbox`: what several boards together ask of
the person, and what stands still for another reason.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date

from basstler.orchestration.inbox.inbox import Inbox
from basstler.orchestration.inbox.matter import Asked, Matter, NextToAct
from basstler.orchestration.inbox.work import WorkPiece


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
