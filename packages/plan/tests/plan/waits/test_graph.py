"""
Tests for :mod:`basstler.plan.waits.graph`: what each open item's wait ends in.
"""

from __future__ import annotations

import pytest

from basstler.plan.waits.ends import WaitEnd, WaitEndKind

from basstler_testing.plan.endless_waits import AwaitedItem, read_wait_graph

# %% the ends


def end_named(*, name: str) -> WaitEnd:
    """
    :param name: What an end of the dataset waits on.
    :return: That end.
    """
    return next(end for end in read_wait_graph().ends() if name in end.names)


@pytest.mark.parametrize(
    ("awaited", "kind"),
    [
        (AwaitedItem.DRAFTED_LATELY, WaitEndKind.BEING_BUILT),
        (AwaitedItem.DRAFTED_AND_PASSING, WaitEndKind.AWAITING_REVIEW),
        (AwaitedItem.DRAFTED_LONG_AGO, WaitEndKind.AWAITING_REVIEW),
        (AwaitedItem.DRAFTED_AND_FAILING, WaitEndKind.STALLED),
        (AwaitedItem.OPEN_FOR_REVIEW, WaitEndKind.AWAITING_REVIEW),
        (AwaitedItem.CLOSED, WaitEndKind.MISSING),
        (AwaitedItem.UNDECIDED, WaitEndKind.AWAITING_ANSWER),
        (AwaitedItem.STARTABLE, WaitEndKind.NOT_STARTED),
        (AwaitedItem.PUT_OFF, WaitEndKind.DEFERRED),
        (AwaitedItem.ELSEWHERE, WaitEndKind.ELSEWHERE),
        (AwaitedItem.ABANDONED_BRANCH, WaitEndKind.MISSING),
        (AwaitedItem.GHOST, WaitEndKind.MISSING),
        (AwaitedItem.CHICKEN, WaitEndKind.CIRCLE),
        (AwaitedItem.EGG, WaitEndKind.CIRCLE),
    ],
)
def test_each_end_is_named_by_the_state_it_is_in(
    awaited: AwaitedItem, kind: WaitEndKind
):
    """
    Every kind of end is told from the others.
    """
    assert end_named(name=awaited).kind is kind


def test_an_end_holds_what_waits_on_it_through_others():
    """
    A wait is followed past the items in between.
    """
    assert end_named(name=AwaitedItem.STARTABLE).held_items == {
        AwaitedItem.WAITS_ONCE,
        AwaitedItem.WAITS_TWICE,
        AwaitedItem.READER,
    }


def test_an_item_naming_the_whole_plan_is_a_direct_dependent():
    """
    Waiting on a plan is waiting on each of its items.
    """
    assert end_named(name=AwaitedItem.STARTABLE).direct_dependents == (
        AwaitedItem.READER,
        AwaitedItem.WAITS_ONCE,
    )


def test_an_item_with_a_second_end_is_not_held_by_one_alone():
    """
    Only an item with a single end is freed by it.
    """
    assert end_named(name=AwaitedItem.STARTABLE).items_held_by_it_alone == {
        AwaitedItem.WAITS_ONCE
    }


def test_a_circle_holds_its_members_and_those_waiting_on_them():
    """
    The members never land, so they wait as much as what depends on them.
    """
    assert end_named(name=AwaitedItem.EGG).held_items == {
        AwaitedItem.CHICKEN,
        AwaitedItem.EGG,
        AwaitedItem.FARMER,
    }


def test_a_landed_dependency_holds_nothing():
    """
    An item whose every dependency merged is not held.
    """
    assert AwaitedItem.WAITS_ON_MERGED not in read_wait_graph().held_items


def test_a_deferred_item_ends_the_wait_though_it_waits_itself():
    """
    What a deferred item depends on does not hold those waiting on it.
    """
    assert (
        AwaitedItem.WAITS_ON_THE_REST
        not in end_named(name=AwaitedItem.STARTABLE).held_items
    )


def test_a_whole_plan_is_waited_on_without_its_deferred_items():
    """
    A deferred item does not hold an item waiting on its plan.
    """
    assert end_named(name=AwaitedItem.PUT_OFF).direct_dependents == (
        AwaitedItem.WAITS_ON_THE_REST,
    )


def test_an_item_of_a_repository_not_followed_is_not_counted():
    """
    Only followed items are open items.
    """
    assert AwaitedItem.ELSEWHERE not in read_wait_graph().open_items


def test_the_end_holding_the_most_comes_first():
    """
    The ends are ranked by how many items they hold.
    """
    held_counts = [len(end.held_items) for end in read_wait_graph().ends()]
    assert held_counts == sorted(held_counts, reverse=True)
