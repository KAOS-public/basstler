import pytest

from test_main import (
    ITEMS,
    NOTHING_TO_UNDO,
    UNDO,
    UNKNOWN_ORDER,
    entry,
    in_all,
    listing,
    open_order,
    order,
    ordered,
    receive,
    show,
    stock,
    undone,
)


def ship(number):
    return {"do": "ship", "order": number}


def cancel(number):
    return {"do": "cancel", "order": number}


def taken(*parts):
    keys = ("item", "place", "count")
    return {"ok": {"taken": [dict(zip(keys, part)) for part in parts]}}


def not_open(state):
    return {"error": "not-open", "state": state}


def state_of(ask, number):
    return ask(show(number))["ok"]["state"]


def test_ship_empties_smallest_places_first_line_by_line(ask):
    for place, count in [("a1", 10), ("cellar", 2), ("shelf", 1), ("attic", 9)]:
        ask(receive("tea", place, count))
    ask(receive("jam", "cellar", 1))
    ask(receive("jam", "shelf", 4))
    ask(order("ann", entry("tea", 3), entry("jam", 2), entry("tea", 10)))
    assert ask(ship(1)) == taken(
        ("tea", "shelf", 1),
        ("tea", "cellar", 2),
        ("tea", "attic", 9),
        ("tea", "a1", 1),
        ("jam", "cellar", 1),
        ("jam", "shelf", 1),
    )
    assert ask(stock("tea")) == listing(("a1", 9))
    assert ask(ITEMS) == in_all(("jam", 3), ("tea", 9))
    assert state_of(ask, 1) == "shipped"


def test_ship_takes_equally_full_places_by_character_codes(ask):
    for place in ["ab", "b", "a1", "a-b", "a"]:
        ask(receive("tea", place, 2))
    ask(order("ann", entry("tea", 9)))
    assert ask(ship(1)) == taken(
        ("tea", "a", 2),
        ("tea", "a-b", 2),
        ("tea", "a1", 2),
        ("tea", "ab", 2),
        ("tea", "b", 1),
    )


def test_ship_counts_only_the_pieces_of_the_item(ask):
    ask(receive("tea", "cellar", 2))
    ask(receive("tea", "shelf", 1))
    ask(receive("jam", "shelf", 9))
    ask(order("ann", entry("tea", 1)))
    assert ask(ship(1)) == taken(("tea", "shelf", 1))


def test_ship_stops_at_the_place_that_fills_the_line(ask):
    ask(receive("tea", "cellar", 5))
    ask(receive("tea", "shelf", 2))
    ask(order("ann", entry("tea", 2)))
    assert ask(ship(1)) == taken(("tea", "shelf", 2))
    assert ask(stock("tea")) == listing(("cellar", 5))


def test_ship_passes_over_emptied_places(ask):
    ask(receive("tea", "cellar", 1))
    ask(receive("tea", "shelf", 1))
    ask(order("ann", entry("tea", 1)))
    ask(order("bob", entry("tea", 1)))
    ask(ship(1))
    assert ask(ship(2)) == taken(("tea", "shelf", 1))


def test_ship_with_too_little_names_first_short_line_and_changes_nothing(ask):
    ask(receive("tea", "shelf", 5))
    ask(receive("jam", "cellar", 1))
    ask(receive("jam", "shelf", 1))
    ask(order("ann", entry("tea", 1), entry("jam", 3), entry("salt", 1)))
    error = {"error": "not-enough", "item": "jam", "have": 2}
    assert ask(ship(1)) == error
    assert ask(ITEMS) == in_all(("jam", 2), ("tea", 5))
    assert state_of(ask, 1) == "open"
    assert ask(UNDO) == undone("order")


def test_cancel_keeps_the_order_and_the_stock(ask):
    ask(receive("tea", "shelf", 1))
    ask(order("ann", entry("tea", 1)))
    assert ask(cancel(1)) == ordered(1)
    expected = open_order(1, "ann", ("tea", 1))
    expected["ok"]["state"] = "cancelled"
    assert ask(show(1)) == expected
    assert ask(ITEMS) == in_all(("tea", 1))
    assert ask(order("bob", entry("tea", 1))) == ordered(2)


@pytest.mark.parametrize("close, state", [(ship, "shipped"), (cancel, "cancelled")])
@pytest.mark.parametrize("again", [ship, cancel])
def test_closed_order_is_not_open(ask, close, state, again):
    ask(receive("tea", "shelf", 1))
    ask(order("ann", entry("tea", 1)))
    assert "ok" in ask(close(1))
    # The state is checked before the stock, which may now be too small.
    assert ask(again(1)) == not_open(state)
    assert ask(UNDO) == undone(close(1)["do"])


@pytest.mark.parametrize("command", [ship, cancel])
@pytest.mark.parametrize("wrong", [0, 2, "1", 1.0, True, None, [1]])
def test_unknown_number_is_refused(ask, command, wrong):
    ask(order("ann", entry("tea", 1)))
    assert ask(command(wrong)) == UNKNOWN_ORDER
    assert ask({"do": command(1)["do"]}) == UNKNOWN_ORDER
    assert ask(UNDO) == undone("order")
    assert ask(UNDO) == NOTHING_TO_UNDO


def test_undo_takes_back_ship(ask):
    ask(receive("tea", "cellar", 1))
    ask(receive("tea", "shelf", 2))
    ask(order("ann", entry("tea", 2)))
    first = ask(ship(1))
    assert ask(UNDO) == undone("ship")
    assert ask(stock("tea")) == listing(("cellar", 1), ("shelf", 2))
    assert state_of(ask, 1) == "open"
    assert ask(ship(1)) == first


def test_undo_takes_back_cancel(ask):
    ask(order("ann", entry("tea", 1)))
    ask(cancel(1))
    assert ask(UNDO) == undone("cancel")
    assert state_of(ask, 1) == "open"
    assert ask(UNDO) == undone("order")
    assert ask(show(1)) == UNKNOWN_ORDER
