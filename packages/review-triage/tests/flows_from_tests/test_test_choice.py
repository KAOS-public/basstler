"""
Tests for choosing the tests whose flows are drawn.
"""

from __future__ import annotations

import pytest

from basstler.flows_from_tests.call_recorder import StepKind
from basstler.flows_from_tests.call_tree import RecordedTest
from basstler.flows_from_tests.test_choice import (
    CandidateTest,
    CoverageFirst,
    EntryFirst,
    EntryHeight,
    ObservedCalls,
)

from .shop import HEAD, ShopFunction, shop_catalog, step


def candidate(name, height, *functions, step_count=1):
    """
    :return: A test entering at *height* that runs *functions*.
    """
    return CandidateTest(
        identifier=name,
        heights=dict.fromkeys(functions, height),
        step_count=step_count,
    )


PROGRAM_TEST = candidate("program", EntryHeight.PROGRAM, "a")
WIDE_TEST = candidate("wide", EntryHeight.PUBLIC, "a", "b")


@pytest.mark.parametrize(
    ("choice", "expected"),
    [
        (EntryFirst(), ("program", "wide")),
        (CoverageFirst(), ("wide",)),
    ],
)
def test_each_way_of_choosing_starts_with_what_it_prefers(choice, expected):
    """
    One starts with the highest entry, the other with the most functions.
    """
    chosen = choice.chosen(candidates=(WIDE_TEST, PROGRAM_TEST))

    assert tuple(each.identifier for each in chosen) == expected


def test_no_more_tests_are_chosen_than_allowed():
    """
    The limit holds even when functions are left over.
    """
    candidates = [candidate(name, EntryHeight.TOP, name) for name in "abc"]

    assert len(EntryFirst(most_flows=2).chosen(candidates=candidates)) == 2


def test_the_smaller_tree_decides_between_equals():
    """
    Of two tests alike in all else, the shorter flow is taken.
    """
    small = candidate("z", EntryHeight.TOP, "a", step_count=2)
    large = candidate("b", EntryHeight.TOP, "a", step_count=9)

    assert EntryFirst().chosen(candidates=(large, small)) == (small,)


def test_how_high_a_test_enters_is_read_from_what_it_calls_first():
    """
    The first call into the program decides the height.
    """
    tree = step(
        "test",
        step("python -m shop.receipt", kind=StepKind.PROGRAM),
        step(ShopFunction.MAIN, step(ShopFunction.RECEIPT_TEXT)),
        step(ShopFunction.RECEIPT_TEXT),
        step(ShopFunction.SELL),
        step("", kind=StepKind.PREPARATION),
        kind=StepKind.PROGRAM,
    )
    test = RecordedTest(identifier="test", outcome="passed", seconds=0, tree=tree)
    observed = ObservedCalls(tests=(test,), catalog=shop_catalog(HEAD))

    assert [observed.height_of(entry=entry) for entry in tree.children] == [
        EntryHeight.PROGRAM,
        EntryHeight.COMMAND,
        EntryHeight.PUBLIC,
        EntryHeight.TOP,
        EntryHeight.INTERNAL,
    ]
