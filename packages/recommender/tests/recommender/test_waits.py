"""
Tests for :mod:`basstler.recommender.waits`: what each open item's wait ends in.
"""

from __future__ import annotations

import pytest

from basstler.recommender.wait_end import WaitEnd, WaitEndKind

from basstler_testing.endless_waits import AwaitedItem, read_waits

# %% the ends


def end_named(*, name: str) -> WaitEnd:
    """
    :param name: What an end of the dataset waits on.
    :return: That end.
    """
    return next(end for end in read_waits().ends() if name in end.names)


@pytest.mark.parametrize(
    ("awaited", "kind"),
    [
        (AwaitedItem.DRAFTED_LATELY, WaitEndKind.BEING_BUILT),
        (AwaitedItem.DRAFTED_AND_PASSING, WaitEndKind.AWAITING_REVIEW),
        (AwaitedItem.DRAFTED_LONG_AGO, WaitEndKind.AWAITING_REVIEW),
        (AwaitedItem.DRAFTED_AND_FAILING, WaitEndKind.STALLED),
        (AwaitedItem.DRAFTED_AND_CONFLICTING, WaitEndKind.STALLED),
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
    assert AwaitedItem.WAITS_ON_MERGED not in read_waits().held_items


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
    assert AwaitedItem.ELSEWHERE not in read_waits().open_items


# %% what an end frees


def test_an_end_frees_what_waits_on_nothing_else():
    """
    What only waits on it through another item still waits on that item.
    """
    assert end_named(name=AwaitedItem.STARTABLE).freed_items == {AwaitedItem.WAITS_ONCE}


def test_an_item_that_still_needs_an_answer_is_not_freed():
    """
    A written question holds an item as much as a dependency does.
    """
    assert end_named(name=AwaitedItem.OPEN_FOR_REVIEW).freed_items == {
        AwaitedItem.BEGUN,
        AwaitedItem.STACKED,
    }


def test_a_circle_frees_only_what_is_outside_it():
    """
    Its members are what has to land.
    """
    assert end_named(name=AwaitedItem.EGG).freed_items == {AwaitedItem.FARMER}


def test_the_end_freeing_the_most_comes_first():
    """
    Of two ends freeing as many items, the one holding more comes first.
    """
    ranks = [(len(end.freed_items), len(end.held_items)) for end in read_waits().ends()]
    assert ranks == sorted(ranks, reverse=True)


# %% what a session could begin


@pytest.mark.parametrize(
    ("held", "is_buildable"),
    [
        (AwaitedItem.BUILDABLE, True),
        (AwaitedItem.BUILDABLE_AFTER_MERGING, True),
        (AwaitedItem.BUILDABLE_ON_THE_STACK, True),
        (AwaitedItem.BEGUN, False),
        (AwaitedItem.UNDECIDED_AND_HELD, False),
        (AwaitedItem.WAITS_ONCE, False),
        (AwaitedItem.WAITS_TWICE, False),
        (AwaitedItem.WAITS_ON_THE_REST, False),
    ],
)
def test_only_an_item_nobody_began_on_finished_branches_could_be_begun(
    held: AwaitedItem, is_buildable: bool
):
    """
    Every branch it would build on holds finished work, and nothing else holds it.
    """
    found = {buildable.name for buildable in read_waits().buildable_items()}
    assert (held in found) is is_buildable


@pytest.mark.parametrize(
    ("held", "branch_names"),
    [
        (AwaitedItem.BUILDABLE, ()),
        (AwaitedItem.BUILDABLE_AFTER_MERGING, ("drafted-and-conflicting",)),
        (AwaitedItem.BUILDABLE_ON_THE_STACK, ("stacked",)),
    ],
)
def test_an_item_that_could_be_begun_names_the_branches_that_conflict(
    held: AwaitedItem, branch_names: tuple[str, ...]
):
    """
    Building on a branch that no longer merges passes its conflicts on.
    """
    [buildable] = [
        buildable
        for buildable in read_waits().buildable_items()
        if buildable.name == held
    ]
    assert buildable.conflicting_branch_names == branch_names
