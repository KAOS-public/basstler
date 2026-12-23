"""Orders of customers: the commands order and show-order."""

import pytest
from test_delivery import entry
from test_listings import ITEMS, in_all
from test_main import bad_count, bad_name, receive, run, run_text
from test_undo import NOTHING, UNDO, undone

UNKNOWN_ORDER = {"error": "unknown-order"}


def order(customer, *lines):
    return {"do": "order", "customer": customer, "lines": list(lines)}


def show(number):
    return {"do": "show-order", "order": number}


def numbered(number):
    return {"ok": {"order": number}}


def priced(line, price=0):
    """A line as show-order lists it."""
    return {**line, "price": price, "amount": line["count"] * price}


def shown(number, customer, *lines):
    """The answer of show-order for an open order of items without a price."""
    found = {"order": number, "customer": customer, "state": "open"}
    return {"ok": {**found, "lines": [priced(line) for line in lines], "amount": 0}}


def test_order_then_show():
    answers = run(order("ann", entry("tea", 2)), show(1))
    assert answers == [numbered(1), shown(1, "ann", entry("tea", 2))]


def test_orders_are_numbered_and_kept_apart():
    answers = run(
        order("ann", entry("tea", 2)),
        order("bob", entry("jam", 1)),
        show(2),
        show(1),
    )
    assert answers == [
        numbered(1),
        numbered(2),
        shown(2, "bob", entry("jam", 1)),
        shown(1, "ann", entry("tea", 2)),
    ]


def test_lines_of_one_item_are_joined_where_the_first_stands():
    lines = [
        entry("tea", 1_000_000),
        entry("jam", 2),
        entry(" TEA ", 1_000_000),
        entry("ale", 3),
        entry("Jam", 4),
    ]
    answers = run(order(" Ann ", *lines), show(1))
    joined = [entry("tea", 2_000_000), entry("jam", 6), entry("ale", 3)]
    assert answers[1] == shown(1, "ann", *joined)


def test_an_order_leaves_the_stock():
    answers = run(receive("tea", "shelf", 1), order("ann", entry("tea", 5)), ITEMS)
    assert answers[1:] == [numbered(1), in_all(("tea", 1))]


@pytest.mark.parametrize("number", [0, -1, 2, 10**30, "1", 1.0, True, None, [1], {}])
def test_unknown_order(number):
    answers = run(order("ann", entry("tea", 1)), show(number))
    assert answers[1] == UNKNOWN_ORDER


def test_order_number_missing_or_endless():
    endless = '{"do": "show-order", "order": %s}\n' % ("1" * 5000)
    assert run({"do": "show-order"}) == [UNKNOWN_ORDER]
    assert run_text(endless) == [UNKNOWN_ORDER]


@pytest.mark.parametrize(
    "request_, error",
    [
        (order("?"), bad_name("customer")),
        (order("ann"), {"error": "bad-list", "field": "lines"}),
        ({"do": "order", "customer": "ann"}, {"error": "bad-list", "field": "lines"}),
        (order("ann", entry("tea", 1), entry("?", 0)), {**bad_name("item"), "line": 2}),
        (order("ann", entry("tea", 0)), {**bad_count(), "line": 1}),
    ],
)
def test_a_wrong_order_is_not_kept(request_, error):
    answers = run(request_, show(1), UNDO)
    assert answers == [error, UNKNOWN_ORDER, NOTHING]


def test_undo_takes_back_an_order_and_frees_its_number():
    answers = run(
        order("ann", entry("tea", 1)),
        order("bob", entry("tea", 1)),
        show(2),
        UNDO,
        show(2),
        order("cid", entry("jam", 1)),
        show(2),
    )
    assert answers[3:] == [
        undone("order"),
        UNKNOWN_ORDER,
        numbered(2),
        shown(2, "cid", entry("jam", 1)),
    ]
