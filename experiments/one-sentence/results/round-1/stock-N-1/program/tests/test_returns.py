"""Tests returned goods."""

import pytest

from test_delivery import entry
from test_limit import full, limit
from test_orders import UNKNOWN, order, show
from test_program import receive, run, stock, stock_answer
from test_shipping import cancel, ship
from test_undo import UNDO, undone

# Order 1, shipped, with 3 tea; no tea is left in stock.
SHIPPED = [
    receive("tea", "shelf", 3),
    order("ann", entry("tea", 2), entry("tea", 1)),
    ship(1),
]


def give_back(number=1, item="tea", count=1, place="shelf"):
    return {"do": "return", "order": number, "item": item, "count": count,
            "place": place}


def left(count):
    return {"ok": {"left": count}}


def too_many(count):
    return {"error": "too-many", "left": count}


def after_shipping(*requests):
    return run(*SHIPPED, *requests)[len(SHIPPED):]


def test_return_puts_pieces_into_any_place_and_counts_down():
    answers = after_shipping(
        give_back(item=" Tea ", place="Attic"),
        give_back(count=3),
        give_back(count=2),
        give_back(),
        stock("tea"),
    )
    assert answers == [
        left(2), too_many(2), left(0), too_many(0),
        stock_answer(("attic", 1), ("shelf", 2)),
    ]


def test_item_that_is_not_in_the_order():
    assert after_shipping(give_back(item="jam")) == [too_many(0)]


def test_returns_are_counted_for_each_order_and_item():
    answers = run(
        receive("tea", "shelf", 2),
        receive("jam", "shelf", 1),
        order("ann", entry("tea", 1), entry("jam", 1)),
        order("bob", entry("tea", 1)),
        ship(1),
        ship(2),
        give_back(1, "tea"),
        give_back(1, "jam"),
        give_back(2, "tea"),
    )
    assert answers[-3:] == [left(0)] * 3


def test_show_order_is_as_before():
    answers = after_shipping(show(1), give_back(count=3), show(1))
    assert answers[0] == answers[2]
    assert answers[2]["ok"]["state"] == "shipped"


@pytest.mark.parametrize("number", ["1", 1.0, True, None, 0, 2])
def test_unknown_order(number):
    assert after_shipping(give_back(number, count=9)) == [UNKNOWN]


@pytest.mark.parametrize("before, state", [
    ([], "open"), ([cancel(1)], "cancelled")])
def test_order_that_is_not_shipped(before, state):
    answers = run(
        order("ann", entry("tea", 1)), *before, give_back(item="jam"))
    assert answers[-1] == {"error": "not-shipped", "state": state}


@pytest.mark.parametrize("wrong, error, field", [
    ({"item": "?", "count": 0}, "bad-name", "item"),
    ({"count": 0, "place": "?"}, "bad-count", "count"),
    ({"place": "?"}, "bad-name", "place"),
])
def test_fields_are_checked_before_the_order(wrong, error, field):
    request_ = {**give_back(number=9), **wrong}
    assert run(request_) == [{"error": error, "field": field}]


def test_full_place_refuses_and_nothing_is_counted():
    answers = after_shipping(
        limit("shelf", 1),
        give_back(count=2),
        give_back(count=4),
        give_back(),
    )
    assert answers[1:] == [full(1), too_many(3), left(2)]


def test_undo_takes_back_the_stock_and_the_count():
    answers = after_shipping(
        give_back(count=3), UNDO, stock("tea"), give_back(count=3))
    assert answers == [left(0), undone("return"), stock_answer(), left(0)]


def test_undoing_a_return_can_warn_of_low_stock():
    minimum = {"do": "minimum", "item": "tea", "count": 1}
    answers = after_shipping(minimum, give_back(), UNDO)
    assert answers[1:] == [left(2), {**undone("return"), "low": ["tea"]}]
