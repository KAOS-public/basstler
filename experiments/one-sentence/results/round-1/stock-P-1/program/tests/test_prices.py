"""Prices: the command price and the amounts that show-order shows."""

import pytest
from test_delivery import entry
from test_main import bad_count, bad_name, receive, run
from test_orders import numbered, order, priced, show
from test_undo import NOTHING, UNDO, undone


def price(item, cents):
    return {"do": "price", "item": item, "price": cents}


def costs(item, cents):
    return {"ok": {"item": item, "price": cents}}


def shown_priced(amount, *lines, state="open"):
    found = {"order": 1, "customer": "ann", "state": state}
    return {"ok": {**found, "lines": list(lines), "amount": amount}}


def test_price_of_a_line_and_of_the_order():
    answers = run(price("tea", 250), order("ann", entry("tea", 2)), show(1))
    assert answers == [
        costs("tea", 250),
        numbered(1),
        shown_priced(500, priced(entry("tea", 2), 250)),
    ]


def test_order_sums_joined_lines_and_items_without_a_price():
    lines = [entry("tea", 2), entry("jam", 3), entry("ale", 4), entry(" TEA", 1)]
    answers = run(price(" Tea ", 250), price("ale", 10), order("ann", *lines), show(1))
    assert answers[0] == costs("tea", 250)
    assert answers[-1] == shown_priced(
        790,
        priced(entry("tea", 3), 250),
        priced(entry("jam", 3)),
        priced(entry("ale", 4), 10),
    )


def test_an_order_keeps_its_prices():
    answers = run(
        order("ann", entry("tea", 2)),
        price("tea", 250),
        show(1),
        UNDO,
        show(1),
    )
    free = shown_priced(0, priced(entry("tea", 2)))
    assert answers[2] == free
    assert answers[4] == free


def test_a_new_price_replaces_the_old_one_only_for_later_orders():
    answers = run(
        price("tea", 250),
        order("ann", entry("tea", 2)),
        price("tea", 300),
        order("ann", entry("tea", 2)),
        show(1),
        show(2),
    )
    assert answers[4] == shown_priced(500, priced(entry("tea", 2), 250))
    assert answers[5]["ok"]["amount"] == 600


@pytest.mark.parametrize("end", ["ship", "cancel"])
def test_a_closed_order_keeps_its_prices(end):
    answers = run(
        receive("tea", "shelf", 2),
        price("tea", 250),
        order("ann", entry("tea", 2)),
        price("tea", 1),
        {"do": end, "order": 1},
        show(1),
    )
    state = {"ship": "shipped", "cancel": "cancelled"}[end]
    line = priced(entry("tea", 2), 250)
    assert answers[-1] == shown_priced(500, line, state=state)


def test_undo_brings_the_old_price_back():
    answers = run(
        price("tea", 250),
        price("tea", 300),
        UNDO,
        order("ann", entry("tea", 1)),
        show(1),
        UNDO,
        UNDO,
        UNDO,
        order("ann", entry("tea", 1)),
        show(1),
    )
    assert answers[2] == undone("price")
    assert answers[4] == shown_priced(250, priced(entry("tea", 1), 250))
    assert answers[5:8] == [undone("order"), undone("price"), NOTHING]
    assert answers[9] == shown_priced(0, priced(entry("tea", 1)))


@pytest.mark.parametrize("cents", [0, 1, 1_000_000])
def test_bounds_of_a_price(cents):
    ordered = order("ann", entry("tea", 2))
    answers = run(price("tea", 5), price("tea", cents), ordered, show(1))
    assert answers[1] == costs("tea", cents)
    assert answers[3]["ok"]["amount"] == 2 * cents


@pytest.mark.parametrize("cents", [-1, 1_000_001, 2.5, 250.0, "250", True, None])
def test_a_bad_price_changes_nothing(cents):
    answers = run(price("tea", cents), UNDO)
    assert answers == [bad_count("price"), NOTHING]


def test_fields_of_price_are_checked_in_order():
    answers = run(price("?", -1), {"do": "price", "item": "tea"})
    assert answers == [bad_name("item"), bad_count("price")]
