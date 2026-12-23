"""Tests placing and showing orders."""

import pytest

from test_delivery import UNDO, bad, delivery, entry
from test_program import receive, run, stock, stock_answer

UNKNOWN = {"error": "unknown-order"}


def order(customer, *lines):
    return {"do": "order", "customer": customer, "lines": list(lines)}


def show(number):
    return {"do": "show-order", "order": number}


def placed(number):
    return {"ok": {"order": number}}


def shown(number, customer, *lines):
    """The answer for an order made while its items had no price."""
    free = [{**line, "price": 0, "amount": 0} for line in lines]
    return {"ok": {"order": number, "customer": customer, "state": "open",
                   "lines": free, "amount": 0}}


def test_orders_are_numbered_from_1_and_shown():
    answers = run(
        order("ann", entry("tea", 2)),
        order(" Bob ", entry("jam", 1)),
        show(1),
        show(2),
    )
    assert answers == [
        placed(1), placed(2),
        shown(1, "ann", entry("tea", 2)),
        shown(2, "bob", entry("jam", 1)),
    ]


def test_entries_for_one_item_are_joined_at_the_first():
    answers = run(
        order("ann", entry("tea", 1_000_000), entry("jam", 2),
              entry(" TEA", 3), entry("ale", 1)),
        show(1),
    )
    assert answers[1] == shown(
        1, "ann", entry("tea", 1_000_003), entry("jam", 2), entry("ale", 1))


def test_order_leaves_the_stock_and_may_exceed_it():
    answers = run(
        receive("tea", "shelf", 1),
        order("ann", entry("tea", 5)),
        stock("tea"),
    )
    assert answers[1:] == [placed(1), stock_answer(("shelf", 1))]


@pytest.mark.parametrize("number", [
    "1", 1.0, True, False, None, 0, -1, 2, [1], {}, 10 ** 30])
def test_unknown_order(number):
    assert run(order("ann", entry("tea", 1)), show(number))[1] == UNKNOWN


def test_missing_order():
    answers = run(order("ann", entry("tea", 1)), {"do": "show-order"})
    assert answers[1] == UNKNOWN


@pytest.mark.parametrize("request_, problem", [
    (order("?"), bad("bad-name", "customer")),
    (order("ann"), bad("bad-list", "lines")),
    (order("ann", entry("tea", 1), entry("jam", 0)),
     bad("bad-count", "count", line=2)),
    (order("ann", entry("?", 0)), bad("bad-name", "item", line=1)),
])
def test_refused_order_takes_no_number(request_, problem):
    answers = run(request_, show(1), order("bob", entry("tea", 1)))
    assert answers == [problem, UNKNOWN, placed(1)]


def test_undone_order_is_gone_and_its_number_is_free():
    answers = run(
        order("ann", entry("tea", 1)),
        delivery("shelf", entry("tea", 1)),
        UNDO,
        show(1),
        UNDO,
        show(1),
        order("bob", entry("jam", 1)),
    )
    assert answers[2:] == [
        {"ok": {"undone": "delivery"}},
        shown(1, "ann", entry("tea", 1)),
        {"ok": {"undone": "order"}},
        UNKNOWN,
        placed(1),
    ]
