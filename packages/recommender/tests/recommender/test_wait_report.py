"""
Tests for :mod:`basstler.recommender.wait_report`: the ends as text and as data.
"""

from __future__ import annotations

import dataclasses

import pytest

from basstler.recommender.review_queue import ReviewQueue
from basstler.recommender.wait_end import CaveatCue, WaitEnd, WaitEndKind
from basstler.recommender.wait_report import WaitMover, WaitReport

from basstler_testing.endless_waits import REPOSITORY, AwaitedItem, read_waits


@pytest.fixture
def report() -> WaitReport:
    """
    The report on the dataset's plans, for an owner without a priority policy.
    """
    waits = read_waits()
    return WaitReport(
        waits=waits,
        repository=REPOSITORY,
        review_queue=waits.review_queue(awaiting_review_limit=None),
    )


@pytest.fixture
def report_over_limit(report: WaitReport) -> WaitReport:
    """
    The same report for an owner whose limit is one pull request too low.
    """
    waiting = report.review_queue.awaiting_review_count
    return dataclasses.replace(
        report,
        review_queue=report.waits.review_queue(awaiting_review_limit=waiting - 1),
    )


def end_of_kind(*, report: WaitReport, kind: WaitEndKind) -> WaitEnd:
    """
    :param report: The report.
    :param kind: A kind of end.
    :return: Its first end of that kind.
    """
    return next(end for end in report.ends if end.kind is kind)


# %% the numbers


def test_an_item_waiting_only_for_a_review_is_worked_on(report: WaitReport):
    """
    A review its owner is asked for is nobody's neglected work.
    """
    assert AwaitedItem.BEGUN not in report.items_worked_on_by_nobody


def test_a_wait_on_the_backlog_is_not_stuck(report: WaitReport):
    """
    An item only waiting for one nobody began yet waits for its turn.
    """
    assert AwaitedItem.WAITS_ONCE in report.items_worked_on_by_nobody
    assert AwaitedItem.WAITS_ONCE not in report.stuck_items


def test_the_largest_ends_hold_what_each_of_them_holds(report: WaitReport):
    """
    An item that two of them hold counts once.
    """
    most = max(len(end.held_items) for end in report.ends)
    [largest] = [end for end in report.ends if len(end.held_items) == most]
    assert report.held_by_the_largest(count=1) == largest.held_items
    assert report.held_by_the_largest(count=len(report.ends)) == report.waits.held_items


@pytest.mark.parametrize(
    ("kind", "mover"),
    [
        (WaitEndKind.AWAITING_REVIEW, WaitMover.YOU),
        (WaitEndKind.AWAITING_ANSWER, WaitMover.YOU),
        (WaitEndKind.NOT_STARTED, WaitMover.ANY_SESSION),
        (WaitEndKind.STALLED, WaitMover.ANY_SESSION),
        (WaitEndKind.BEING_BUILT, WaitMover.ALREADY_MOVING),
        (WaitEndKind.ELSEWHERE, WaitMover.ALREADY_MOVING),
        (WaitEndKind.DEFERRED, WaitMover.NOBODY),
        (WaitEndKind.CIRCLE, WaitMover.NOBODY),
        (WaitEndKind.MISSING, WaitMover.NOBODY),
    ],
)
def test_each_kind_of_end_names_who_has_to_move(kind: WaitEndKind, mover: WaitMover):
    """
    No kind is left to a default nobody chose.
    """
    assert WaitMover.of_kind(kind=kind) is mover


# %% the text


def test_the_text_says_how_many_ends_it_leaves_out(report: WaitReport):
    """
    A cut list never reads as a whole one.
    """
    assert f"{len(report.ends) - 1} more ends" in report.text(limit=1)


def test_the_text_says_what_the_plan_warns_of(report: WaitReport):
    """
    A note's sentence on an overlap or a question is read before the item is begun.
    """
    [startable] = [end for end in report.ends if AwaitedItem.STARTABLE in end.names]
    overlap, question = startable.caveats
    assert CaveatCue.OVERLAP in overlap.lower()
    assert CaveatCue.QUESTION in question.lower()
    assert overlap in report.text(limit=len(report.ends))


def test_the_text_names_the_branches_an_item_could_be_begun_on(report: WaitReport):
    """
    Each says whether it still merges.
    """
    lines = report.text(limit=len(report.ends)).splitlines()
    [clean] = [line for line in lines if f"{AwaitedItem.BUILDABLE} on" in line]
    [conflicting] = [
        line for line in lines if f"{AwaitedItem.BUILDABLE_AFTER_MERGING} on" in line
    ]
    assert "conflicts" not in clean
    assert "conflicts: drafted-and-conflicting" in conflicting


# %% the owner's own limit


def test_nothing_new_is_advised_over_the_owners_limit(report_over_limit: WaitReport):
    """
    The kickoff command is still named, after the review that comes first.
    """
    startable = end_of_kind(report=report_over_limit, kind=WaitEndKind.NOT_STARTED)
    way_out = startable.way_out(review_queue=report_over_limit.review_queue)
    assert way_out != startable.way_out(
        review_queue=dataclasses.replace(
            report_over_limit.review_queue, awaiting_review_limit=None
        )
    )
    assert report_over_limit.review_queue.explanation in report_over_limit.text(limit=1)


def test_the_limit_itself_may_be_reached(report: WaitReport):
    """
    A policy allowing three waiting pull requests is kept with three waiting.
    """
    waiting = report.review_queue.awaiting_review_count
    assert not report.waits.review_queue(awaiting_review_limit=waiting).is_over_limit


def test_every_pull_request_left_for_review_is_counted():
    """
    Three drafts, two quiet and one passing, and one out of draft.
    """
    assert read_waits().review_queue(awaiting_review_limit=2) == ReviewQueue(
        awaiting_review_count=4, awaiting_review_limit=2
    )


def test_the_text_quotes_what_blocks_an_end(report: WaitReport):
    """
    The owner reads the written question where the end is named.
    """
    [question] = end_of_kind(
        report=report, kind=WaitEndKind.AWAITING_ANSWER
    ).open_questions
    assert question in report.text(limit=len(report.ends))


# %% what may be shared


def test_the_data_names_the_ends_in_their_order(report: WaitReport):
    """
    A script reads the ranking the page shows.
    """
    assert [entry["names"] for entry in report.to_json()["ends"]] == [
        list(end.shareable_names) for end in report.ends
    ]


def test_no_caveat_leaves_the_terminal(report: WaitReport):
    """
    A plan's note may quote what only the plan's owner may read, so the data only counts
    what it warns of.
    """
    [startable] = [end for end in report.ends if AwaitedItem.STARTABLE in end.names]
    assert startable.to_json()["caveat_count"] == len(startable.caveats)
    assert all(caveat not in str(report.to_json()) for caveat in startable.caveats)


def test_no_blocker_leaves_the_terminal(report: WaitReport):
    """
    A written blocker may quote what only the plan's owner may read.
    """
    [question] = end_of_kind(
        report=report, kind=WaitEndKind.AWAITING_ANSWER
    ).open_questions
    assert question not in str(report.to_json())


def test_an_item_of_another_repository_is_counted_and_not_named(report: WaitReport):
    """
    The other repository may be private.
    """
    elsewhere = end_of_kind(report=report, kind=WaitEndKind.ELSEWHERE)
    assert elsewhere.title not in str(report.to_json())
    assert AwaitedItem.ELSEWHERE not in str(report.to_json())
