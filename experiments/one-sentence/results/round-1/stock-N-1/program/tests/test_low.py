"""Tests the warning of low stock."""

import pytest

from test_program import move, receive, run, take
from test_undo import UNDO, undone


def minimum(item, count):
    return {"do": "minimum", "item": item, "count": count}


def minimum_set(item, count, **extra):
    return {"ok": {"item": item, "minimum": count}, **extra}


def order(*lines):
    return {"do": "order", "customer": "ann", "lines": [
        {"item": item, "count": count} for item, count in lines]}


def test_warns_when_an_item_becomes_low_and_only_then():
    answers = run(
        receive("tea", "shelf", 7),
        minimum(" TEA ", 5),
        take("tea", "shelf", 2),
        take("tea", "shelf", 1),
        take("tea", "shelf", 1),
    )
    assert answers[1:] == [
        minimum_set("tea", 5),
        {"ok": {"count": 5}},
        {"ok": {"count": 4}, "low": ["tea"]},
        {"ok": {"count": 3}},
    ]


def test_warns_again_after_the_item_was_filled_up():
    answers = run(
        minimum("tea", 2),
        receive("tea", "shelf", 2),
        take("tea", "shelf", 1),
    )
    assert answers == [
        minimum_set("tea", 2, low=["tea"]),
        {"ok": {"count": 2}},
        {"ok": {"count": 1}, "low": ["tea"]},
    ]


def test_total_of_all_places_counts():
    answers = run(
        receive("tea", "shelf", 5),
        minimum("tea", 5),
        move("tea", "shelf", "cellar", 5),
    )
    assert answers[1:] == [minimum_set("tea", 5), {"ok": {"from": 0, "to": 5}}]


def test_zero_removes_the_minimum():
    answers = run(
        receive("tea", "shelf", 1),
        minimum("tea", 1),
        minimum("tea", 0),
        take("tea", "shelf", 1),
    )
    assert answers[2:] == [minimum_set("tea", 0), {"ok": {"count": 0}}]


def test_names_items_sorted_by_character_codes():
    answers = run(
        receive("a2", "shelf", 1),
        receive("a-z", "shelf", 1),
        minimum("a2", 1),
        minimum("a-z", 1),
        order(("a2", 1), ("a-z", 1)),
    )
    assert answers[-1]["low"] == ["a-z", "a2"]


def test_undo_warns():
    answers = run(
        receive("tea", "shelf", 1),
        minimum("tea", 1),
        UNDO,
        UNDO,
        minimum("tea", 1),
    )
    assert answers[2:] == [
        undone("minimum"),
        undone("receive"),
        minimum_set("tea", 1, low=["tea"]),
    ]


def test_undo_that_makes_an_item_low_names_it():
    answers = run(
        minimum("tea", 1),
        receive("tea", "shelf", 1),
        UNDO,
        minimum("tea", 0),
        UNDO,
    )
    assert answers[2] == {**undone("receive"), "low": ["tea"]}
    assert answers[4] == undone("minimum") | {"low": ["tea"]}


@pytest.mark.parametrize("request_", [
    {"do": "items"}, take("tea", "shelf", 1), order(("tea", 1)),
])
def test_already_low_item_is_not_named(request_):
    answers = run(minimum("tea", 1), request_)
    assert "low" not in answers[-1]


@pytest.mark.parametrize("count", [-1, 1_000_001, 5.0, "5", True, None])
def test_bad_count_is_refused(count):
    assert run(minimum("tea", count)) == [
        {"error": "bad-count", "field": "count"}]


def test_bounds_and_bad_name():
    assert run(minimum("tea", 1_000_000), minimum("?", -1)) == [
        minimum_set("tea", 1_000_000, low=["tea"]),
        {"error": "bad-name", "field": "item"},
    ]


SHIP = {"do": "ship", "order": 1}
CANCEL = {"do": "cancel", "order": 1}
REDO = {"do": "redo"}


def stocked_with_minimum(count, least, *requests):
    """Return the answers to the requests, made with tea stocked."""
    return run(
        receive("tea", "shelf", count), minimum("tea", least), *requests)[2:]


def test_order_makes_an_item_low_and_shipping_it_gives_no_warning():
    answers = stocked_with_minimum(10, 5, order(("tea", 6)), SHIP)
    assert answers[0] == {"ok": {"order": 1}, "low": ["tea"]}
    assert "ok" in answers[1] and "low" not in answers[1]


def test_all_open_orders_and_lines_count_together():
    answers = stocked_with_minimum(
        10, 5, order(("tea", 2), ("tea", 3)), order(("tea", 1)))
    assert answers == [
        {"ok": {"order": 1}}, {"ok": {"order": 2}, "low": ["tea"]}]


@pytest.mark.parametrize("close", [SHIP, CANCEL])
def test_shipped_and_cancelled_orders_do_not_count(close):
    answers = stocked_with_minimum(
        20, 5, order(("tea", 6)), close, order(("tea", 9)))
    assert "low" not in answers[-1]


def test_minimum_counts_the_open_orders():
    answers = run(
        receive("tea", "shelf", 10), order(("tea", 6)), minimum("tea", 5))
    assert answers[-1] == minimum_set("tea", 5, low=["tea"])


def test_difference_may_be_negative():
    answers = run(order(("tea", 3)), minimum("tea", 1))
    assert answers[-1] == minimum_set("tea", 1, low=["tea"])


def test_item_without_minimum_is_never_low_however_much_is_ordered():
    answers = run(
        order(("tea", 3)), minimum("tea", 0), order(("tea", 1), ("jam", 1)))
    assert all("low" not in reply for reply in answers)


def test_undo_and_redo_of_order_and_cancel_warn():
    answers = stocked_with_minimum(
        10, 5, order(("tea", 6)), UNDO, REDO, CANCEL, UNDO)
    assert answers[1:] == [
        undone("order"),
        {"ok": {"redone": "order"}, "low": ["tea"]},
        {"ok": {"order": 1}},
        {**undone("cancel"), "low": ["tea"]},
    ]
