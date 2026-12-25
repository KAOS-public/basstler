import pytest

from test_limits import full, limit
from test_low_stock import low, minimum
from test_main import ITEMS, NOTHING_TO_UNDO, UNDO, UNKNOWN_ORDER
from test_main import bad_count, bad_name, entry, in_all, listing
from test_main import order, receive, show, stock, undone
from test_shipping import cancel, ship, state_of


def return_(number, item, count, place):
    fields = {"order": number, "item": item, "count": count, "place": place}
    return {"do": "return", **fields}


def left(count):
    return {"ok": {"left": count}}


def too_many(count):
    return {"error": "too-many", "left": count}


def ship_tea(ask, count):
    """Receive the tea, then order and ship all of it as order 1."""
    ask(receive("tea", "shelf", count))
    ask(order("ann", entry("tea", count)))
    ask(ship(1))


def test_return_puts_pieces_into_any_place(ask):
    ship_tea(ask, 2)
    assert ask(return_(1, " TEA ", 1, " Cellar ")) == left(1)
    assert ask(stock("tea")) == listing(("cellar", 1))


def test_returns_add_up_to_what_was_ordered(ask):
    ask(receive("tea", "shelf", 5))
    ask(order("ann", entry("tea", 2), entry("tea", 3)))
    ask(ship(1))
    assert ask(return_(1, "tea", 3, "shelf")) == left(2)
    assert ask(return_(1, "tea", 3, "shelf")) == too_many(2)
    assert ask(return_(1, "tea", 2, "shelf")) == left(0)
    assert ask(return_(1, "tea", 1, "shelf")) == too_many(0)
    assert ask(ITEMS) == in_all(("tea", 5))


def test_each_order_and_item_is_counted_on_its_own(ask):
    ask(receive("tea", "shelf", 4))
    ask(receive("jam", "shelf", 2))
    ask(order("ann", entry("tea", 2), entry("jam", 2)))
    ask(order("bob", entry("tea", 2)))
    ask(ship(1))
    ask(ship(2))
    assert ask(return_(1, "tea", 2, "shelf")) == left(0)
    assert ask(return_(1, "jam", 1, "shelf")) == left(1)
    assert ask(return_(2, "tea", 1, "shelf")) == left(1)


def test_item_not_in_the_order(ask):
    ship_tea(ask, 1)
    assert ask(return_(1, "jam", 1, "shelf")) == too_many(0)


def test_order_is_shown_as_before(ask):
    ship_tea(ask, 1)
    before = ask(show(1))
    ask(return_(1, "tea", 1, "shelf"))
    assert ask(show(1)) == before
    assert state_of(ask, 1) == "shipped"


@pytest.mark.parametrize("wrong", [0, 2, "1", 1.0, True, None, [1]])
def test_unknown_order(ask, wrong):
    ship_tea(ask, 1)
    assert ask(return_(wrong, "tea", 9, "shelf")) == UNKNOWN_ORDER


@pytest.mark.parametrize("close, state", [(None, "open"), (cancel, "cancelled")])
def test_order_that_is_not_shipped(ask, close, state):
    ask(order("ann", entry("tea", 1)))
    if close:
        ask(close(1))
    expected = {"error": "not-shipped", "state": state}
    assert ask(return_(1, "jam", 9, "shelf")) == expected


@pytest.mark.parametrize(
    "item, count, place, error",
    [
        ("?", 0, "?", bad_name("item")),
        ("tea", 0, "?", bad_count("count")),
        ("tea", 1, "?", bad_name("place")),
    ],
)
def test_fields_are_checked_before_the_order(ask, item, count, place, error):
    assert ask(return_(9, item, count, place)) == error


def test_full_place_refuses_and_nothing_is_returned(ask):
    ship_tea(ask, 2)
    ask(limit("shelf", 1))
    assert ask(return_(1, "tea", 3, "shelf")) == too_many(2)
    assert ask(return_(1, "tea", 2, "shelf")) == full(1)
    assert ask(return_(1, "tea", 1, "shelf")) == left(1)


def test_return_ends_being_low_and_undo_brings_it_back(ask):
    ship_tea(ask, 2)
    ask(minimum("tea", 1))
    assert ask(return_(1, "tea", 1, "shelf")) == left(1)
    assert ask(UNDO) == low(undone("return"), "tea")


def test_undo_takes_back_return(ask):
    ship_tea(ask, 2)
    ask(return_(1, "tea", 1, "shelf"))
    ask(return_(1, "tea", 1, "cellar"))
    assert ask(UNDO) == undone("return")
    assert ask(stock("tea")) == listing(("shelf", 1))
    assert ask(return_(1, "tea", 2, "shelf")) == too_many(1)
    assert ask(UNDO) == undone("return")
    assert ask(return_(1, "tea", 2, "shelf")) == left(0)


def test_refused_return_is_no_change(ask):
    assert ask(return_(1, "tea", 1, "shelf")) == UNKNOWN_ORDER
    assert ask(UNDO) == NOTHING_TO_UNDO
