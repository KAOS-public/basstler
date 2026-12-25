import pytest

from test_main import NOTHING_TO_UNDO, UNDO, bad_count, bad_name, undone
from test_main import entry, open_order, order, ordered, receive, show
from test_shipping import cancel, ship, taken


def price(item, cents):
    return {"do": "price", "item": item, "price": cents}


def priced(item, cents):
    return {"ok": {"item": item, "price": cents}}


def test_example_of_the_requirement(ask):
    assert ask(price("tea", 250)) == priced("tea", 250)
    ask(order("ann", entry("tea", 2)))
    line = {"item": "tea", "count": 2, "price": 250, "amount": 500}
    shown = {"order": 1, "customer": "ann", "state": "open"}
    assert ask(show(1)) == {"ok": {**shown, "lines": [line], "amount": 500}}


def test_order_sums_its_joined_lines_and_unpriced_items_cost_nothing(ask):
    ask(price(" TEA ", 250))
    ask(price("jam", 99))
    lines = [entry("tea", 1), entry("jam", 3), entry("salt", 4), entry("Tea", 2)]
    ask(order("ann", *lines))
    expected = open_order(1, "ann", ("tea", 3, 250), ("jam", 3, 99), ("salt", 4))
    assert expected["ok"]["amount"] == 1047
    assert ask(show(1)) == expected


def test_order_keeps_the_prices_of_its_time(ask):
    ask(price("tea", 250))
    ask(order("ann", entry("tea", 2), entry("jam", 1)))
    ask(price("tea", 300))
    ask(price("jam", 50))
    ask(order("bob", entry("tea", 2), entry("jam", 1)))
    first = (("tea", 2, 250), ("jam", 1))
    assert ask(show(1)) == open_order(1, "ann", *first)
    assert ask(show(2)) == open_order(2, "bob", ("tea", 2, 300), ("jam", 1, 50))


@pytest.mark.parametrize(
    "close, state, reply",
    [
        (ship, "shipped", taken(("tea", "shelf", 2))),
        (cancel, "cancelled", ordered(1)),
    ],
)
def test_closed_order_keeps_its_prices(ask, close, state, reply):
    ask(receive("tea", "shelf", 2))
    ask(price("tea", 10))
    ask(order("ann", entry("tea", 2)))
    ask(price("tea", 20))
    assert ask(close(1)) == reply
    expected = open_order(1, "ann", ("tea", 2, 10))
    expected["ok"]["state"] = state
    assert ask(show(1)) == expected


def test_undo_takes_back_prices_one_by_one(ask):
    ask(price("tea", 10))
    ask(price("tea", 20))
    assert ask(UNDO) == undone("price")
    ask(order("ann", entry("tea", 1)))
    assert ask(show(1)) == open_order(1, "ann", ("tea", 1, 10))
    assert ask(UNDO) == undone("order")
    assert ask(UNDO) == undone("price")
    ask(order("ann", entry("tea", 1)))
    assert ask(show(1)) == open_order(1, "ann", ("tea", 1))
    assert ask(UNDO) == undone("order")
    assert ask(UNDO) == NOTHING_TO_UNDO


@pytest.mark.parametrize("cents", [1, 1_000_000])
def test_bounds_of_price_are_accepted(ask, cents):
    assert ask(price("tea", cents)) == priced("tea", cents)


@pytest.mark.parametrize("wrong", [0, -1, 1_000_001, 2.5, 5.0, True, "1", None])
def test_wrong_price_is_refused_and_changes_nothing(ask, wrong):
    assert ask(price("tea", wrong)) == bad_count("price")
    assert ask(UNDO) == NOTHING_TO_UNDO


def test_item_is_checked_before_price(ask):
    assert ask(price("?", 0)) == bad_name("item")
    assert ask({"do": "price", "item": "tea"}) == bad_count("price")
