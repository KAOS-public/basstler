"""
Tests for :mod:`basstler.plan.waits.report`: the ends as text, as data and as a page.
"""

from __future__ import annotations

import pytest

from basstler.plan.dependencies import PlanDirectory
from basstler.plan.waits.ends import WaitEnd, WaitEndKind
from basstler.plan.waits.graph import WaitGraph
from basstler.plan.waits.report import WaitMover, WaitReport

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.plan.endless_waits import (
    REPOSITORY,
    AwaitedItem,
    read_wait_graph,
)


@pytest.fixture
def report() -> WaitReport:
    """
    The report on the dataset's plans.
    """
    return WaitReport(graph=read_wait_graph(), repository=REPOSITORY)


def end_of_kind(*, report: WaitReport, kind: WaitEndKind) -> WaitEnd:
    """
    :param report: The report.
    :param kind: A kind of end.
    :return: Its first end of that kind.
    """
    return next(end for end in report.ends if end.kind is kind)


# %% the numbers


def test_only_the_items_with_an_end_nobody_works_on_are_counted(report: WaitReport):
    """
    Every held item of the dataset has an end that is not started, or a circle.
    """
    assert report.items_worked_on_by_nobody == report.graph.held_items


def test_the_first_ends_hold_what_each_of_them_holds(report: WaitReport):
    """
    An item that two of them hold counts once.
    """
    first, second = report.ends[:2]
    assert report.held_by_first(count=2) == first.held_items | second.held_items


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
    last_line = report.text(limit=1).splitlines()[-1]
    assert last_line.startswith(str(len(report.ends) - 1))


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


def test_no_blocker_leaves_the_terminal(report: WaitReport):
    """
    A written blocker may quote what only the plan's owner may read.
    """
    [question] = end_of_kind(
        report=report, kind=WaitEndKind.AWAITING_ANSWER
    ).open_questions
    assert question not in report.html()
    assert question not in str(report.to_json())


def test_an_item_of_another_repository_is_counted_and_not_named(report: WaitReport):
    """
    The other repository may be private.
    """
    elsewhere = end_of_kind(report=report, kind=WaitEndKind.ELSEWHERE)
    assert elsewhere.title not in report.html()
    assert AwaitedItem.ELSEWHERE not in report.html()
    assert elsewhere.title not in str(report.to_json())
    assert AwaitedItem.ELSEWHERE not in str(report.to_json())


def test_a_page_without_a_wait_still_renders(report: WaitReport):
    """
    Plans with nothing open have no first end to put in the heading.
    """
    nothing_read = WaitGraph(
        plan_directory=PlanDirectory(directory=DatasetLocation.DEPENDENCY_USE),
        activity=report.graph.activity,
    )
    page = WaitReport(graph=nothing_read, repository=REPOSITORY).html()
    assert "<details" not in page


def test_the_page_lists_each_end_once(report: WaitReport):
    """
    Every end has a row of its own.
    """
    assert report.html().count("<details") == len(report.ends)
