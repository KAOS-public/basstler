"""Tests of the minimum of an item and the warning of low stock."""

import pytest

from test_main import UNDO, move, receive, run, take


def minimum(item, count):
    return {"do": "minimum", "item": item, "count": count}


def order(*lines):
    return {"do": "order", "customer": "ann",
            "lines": [{"item": item, "count": count} for item, count in lines]}


def warnings(*requests):
    """Return what each answer names as low, or None without the key."""
    return [answer.get("low") for answer in run(*requests)]


def test_the_example_of_the_requirement():
    assert run(
        receive("tea", "shelf", 7),
        minimum(" Tea", 5),
        take("tea", "shelf", 3),
    )[1:] == [
        {"ok": {"item": "tea", "minimum": 5}},
        {"ok": {"count": 4}, "low": ["tea"]},
    ]


def test_only_a_total_below_the_minimum_is_low():
    assert warnings(
        receive("tea", "shelf", 4),
        receive("tea", "cellar", 2),
        minimum("tea", 5),
        take("tea", "shelf", 1),
        move("tea", "shelf", "cellar", 3),
        take("tea", "cellar", 1),
    ) == [None, None, None, None, None, ["tea"]]


def test_an_item_already_low_is_not_named_until_it_was_enough_again():
    assert warnings(
        minimum("tea", 2),
        minimum("tea", 3),
        receive("tea", "shelf", 1),
        receive("tea", "shelf", 2),
        take("tea", "shelf", 1),
    ) == [["tea"], None, None, None, ["tea"]]


def test_a_minimum_of_0_removes_it():
    answers = run(
        minimum("tea", 2),
        minimum("tea", 0),
        receive("tea", "shelf", 1),
        take("tea", "shelf", 1),
    )
    assert answers[1] == {"ok": {"item": "tea", "minimum": 0}}
    assert [answer.get("low") for answer in answers[1:]] == [None, None, None]


def test_several_items_are_named_sorted():
    assert warnings(
        receive("tea", "shelf", 1),
        receive("jam", "shelf", 1),
        minimum("tea", 1),
        minimum("jam", 1),
        order(("tea", 1), ("jam", 1)),
        {"do": "ship", "order": 1},
    )[-2:] == [["jam", "tea"], None]


def test_undo_of_receiving_can_make_an_item_low():
    assert warnings(
        minimum("tea", 1), receive("tea", "shelf", 1), UNDO,
    ) == [["tea"], None, ["tea"]]


def test_undo_restores_the_minimum_before():
    assert warnings(
        minimum("tea", 2),
        minimum("tea", 0),
        UNDO,   # back to 2, so low again
        UNDO,   # back to none
        receive("tea", "shelf", 1),
    ) == [["tea"], None, ["tea"], None, None]


def test_a_refused_call_has_no_warning_and_changes_nothing():
    answers = run(
        receive("tea", "shelf", 2),
        minimum("tea", 2),
        take("tea", "shelf", 3),
        take("tea", "shelf", 1),
    )
    assert answers[2:] == [
        {"error": "not-enough", "have": 2},
        {"ok": {"count": 1}, "low": ["tea"]},
    ]


@pytest.mark.parametrize("count", [-1, 1_000_001, 1.0, "1", True, None])
def test_wrong_counts_are_refused(count):
    assert run(minimum("tea", count)) == [
        {"error": "bad-count", "field": "count"}]


def test_the_largest_count_is_allowed_and_the_name_is_checked_first():
    assert run(minimum("tea", 1_000_000), minimum("1", -1)) == [
        {"ok": {"item": "tea", "minimum": 1_000_000}, "low": ["tea"]},
        {"error": "bad-name", "field": "item"},
    ]


SHIP = {"do": "ship", "order": 1}
CANCEL = {"do": "cancel", "order": 1}


def test_an_order_can_make_an_item_low_and_shipping_it_does_not_again():
    assert run(
        receive("tea", "shelf", 10),
        minimum("tea", 5),
        order(("tea", 6)),
        SHIP,
    )[2:] == [
        {"ok": {"order": 1}, "low": ["tea"]},
        {"ok": {"taken": [{"item": "tea", "place": "shelf", "count": 6}]}},
    ]


def test_all_open_orders_and_all_their_lines_of_an_item_count():
    assert warnings(
        receive("tea", "shelf", 10),
        minimum("tea", 5),
        order(("tea", 2), ("tea", 2)),
        order(("tea", 1)),
        order(("tea", 1)),
    ) == [None, None, None, None, ["tea"]]


def test_setting_a_minimum_counts_the_open_orders():
    assert warnings(
        receive("tea", "shelf", 5), order(("tea", 1)), minimum("tea", 5),
    ) == [None, None, ["tea"]]


def test_a_cancelled_order_does_not_count():
    assert warnings(
        receive("tea", "shelf", 5),
        minimum("tea", 5),
        order(("tea", 1)),
        CANCEL,
        take("tea", "shelf", 1),
    ) == [None, None, ["tea"], None, ["tea"]]


def test_a_shipped_order_does_not_count():
    assert warnings(
        receive("tea", "shelf", 10),
        order(("tea", 3)),
        SHIP,
        minimum("tea", 7),
        take("tea", "shelf", 1),
    ) == [None, None, None, None, ["tea"]]


def test_undo_and_redo_of_an_order_and_its_cancelling():
    redo = {"do": "redo"}
    assert warnings(
        minimum("tea", 1),
        receive("tea", "shelf", 1),
        order(("tea", 1)),
        UNDO,
        redo,
        CANCEL,
        UNDO,
    ) == [["tea"], None, ["tea"], None, ["tea"], None, ["tea"]]


@pytest.mark.parametrize("requests", [
    [order(("tea", 1))],
    [minimum("tea", 1), minimum("tea", 0), order(("tea", 1))],
])
def test_without_a_minimum_a_negative_difference_is_not_low(requests):
    assert warnings(*requests)[-1] is None
