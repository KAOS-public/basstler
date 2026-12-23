"""Shipping and cancelling orders: the commands ship and cancel."""

import pytest
from test_delivery import entry
from test_listings import ITEMS, in_all
from test_main import places, receive, run, stock
from test_orders import UNKNOWN_ORDER, numbered, order, show, shown
from test_undo import NOTHING, UNDO, undone


def ship(number):
    return {"do": "ship", "order": number}


def cancel(number):
    return {"do": "cancel", "order": number}


def part(item, place, count):
    return {"item": item, "place": place, "count": count}


def shipped(*taken):
    return {"ok": {"taken": list(taken)}}


def short(item, have):
    return {"error": "not-enough", "item": item, "have": have}


def not_open(state):
    return {"error": "not-open", "state": state}


def in_state(state, answer):
    return {"ok": {**answer["ok"], "state": state}}


def test_ship_empties_one_place_before_the_next():
    answers = run(
        receive("tea", "shelf", 3),
        receive("tea", "cellar", 1),
        order("ann", entry("tea", 2)),
        ship(1),
        stock("tea"),
        show(1),
    )
    assert answers[3:] == [
        shipped(part("tea", "cellar", 1), part("tea", "shelf", 1)),
        places(shelf=2),
        in_state("shipped", shown(1, "ann", entry("tea", 2))),
    ]


def test_equal_places_are_sorted_by_character_codes():
    names = ["b", "a2", "a10", "a-z", "a"]
    answers = run(
        *[receive("tea", name, 1) for name in names],
        order("ann", entry("tea", 4)),
        ship(1),
        stock("tea"),
    )
    taken = [part("tea", name, 1) for name in ["a", "a-z", "a10", "a2"]]
    assert answers[-2:] == [shipped(*taken), places(b=1)]


def test_ship_begins_with_the_place_holding_the_fewest():
    answers = run(
        receive("tea", "cellar", 5),
        receive("tea", "shelf", 2),
        order("ann", entry("tea", 3)),
        ship(1),
        stock("tea"),
    )
    assert answers[-2:] == [
        shipped(part("tea", "shelf", 2), part("tea", "cellar", 1)),
        places(cellar=4),
    ]


def test_fewest_first_then_by_name_among_equals():
    held = {"a": 10, "b": 2, "c": 9, "d": 2}
    answers = run(
        *[receive("tea", name, count) for name, count in held.items()],
        order("ann", entry("tea", 23)),
        ship(1),
    )
    taken = [part("tea", name, held[name]) for name in ["b", "d", "c", "a"]]
    assert answers[-1] == shipped(*taken)


def test_each_line_counts_only_the_pieces_of_its_item():
    answers = run(
        receive("tea", "attic", 1),
        receive("tea", "shelf", 2),
        receive("ale", "attic", 4),
        receive("ale", "shelf", 3),
        order("ann", entry("tea", 2), entry("ale", 4)),
        ship(1),
    )
    assert answers[-1] == shipped(
        part("tea", "attic", 1),
        part("tea", "shelf", 1),
        part("ale", "shelf", 3),
        part("ale", "attic", 1),
    )


def test_the_counts_at_the_time_of_shipping_decide():
    answers = run(
        receive("tea", "a", 1),
        receive("tea", "b", 2),
        order("ann", entry("tea", 1)),
        receive("tea", "a", 4),
        ship(1),
    )
    assert answers[-1] == shipped(part("tea", "b", 1))


def test_ship_takes_line_by_line():
    answers = run(
        receive("ale", "attic", 5),
        receive("tea", "shelf", 5),
        receive("tea", "attic", 5),
        order("ann", entry("tea", 5), entry("ale", 5)),
        ship(1),
        ITEMS,
    )
    taken = [part("tea", "attic", 5), part("ale", "attic", 5)]
    assert answers[-2:] == [shipped(*taken), in_all(("tea", 5))]


def test_an_emptied_place_is_passed_over():
    answers = run(
        receive("tea", "a", 1),
        receive("tea", "b", 2),
        order("ann", entry("tea", 1)),
        order("bob", entry("tea", 2)),
        ship(1),
        ship(2),
    )
    assert answers[-1] == shipped(part("tea", "b", 2))


def test_too_few_reports_the_first_short_line_and_changes_nothing():
    lines = [entry("tea", 1), entry("jam", 3), entry("ale", 1)]
    answers = run(
        receive("tea", "shelf", 1),
        receive("jam", "shelf", 1),
        receive("jam", "cellar", 1),
        order("ann", *lines),
        ship(1),
        ITEMS,
        show(1),
        UNDO,
        show(1),
    )
    assert answers[4:] == [
        short("jam", 2),
        in_all(("jam", 2), ("tea", 1)),
        shown(1, "ann", *lines),
        undone("order"),
        UNKNOWN_ORDER,
    ]


def test_an_item_never_stocked():
    answers = run(order("ann", entry("tea", 1)), ship(1))
    assert answers[1] == short("tea", 0)


def test_cancel_keeps_the_order_and_the_stock():
    answers = run(
        receive("tea", "shelf", 1),
        order("ann", entry("tea", 9)),
        cancel(1),
        show(1),
        ITEMS,
        order("bob", entry("tea", 1)),
    )
    assert answers[2:] == [
        numbered(1),
        in_state("cancelled", shown(1, "ann", entry("tea", 9))),
        in_all(("tea", 1)),
        numbered(2),
    ]


@pytest.mark.parametrize("command", [ship, cancel])
@pytest.mark.parametrize("number", [0, 2, "1", 1.0, True, None, [1], {}])
def test_unknown_order(command, number):
    answers = run(order("ann", entry("tea", 1)), command(number))
    assert answers[1] == UNKNOWN_ORDER


@pytest.mark.parametrize("command", ["ship", "cancel"])
def test_order_number_missing(command):
    assert run({"do": command}) == [UNKNOWN_ORDER]


@pytest.mark.parametrize("again", [ship, cancel])
@pytest.mark.parametrize("first, state", [(ship, "shipped"), (cancel, "cancelled")])
def test_only_an_open_order(first, state, again):
    # No stock is left after shipping: not-open wins over not-enough.
    answers = run(
        receive("tea", "shelf", 1),
        order("ann", entry("tea", 1)),
        first(1),
        again(1),
        UNDO,
    )
    assert answers[-2:] == [not_open(state), undone(first(1)["do"])]


def test_undo_takes_back_the_whole_shipment():
    answers = run(
        receive("tea", "cellar", 1),
        receive("tea", "shelf", 1),
        order("ann", entry("tea", 2)),
        ship(1),
        UNDO,
        stock("tea"),
        show(1),
        ship(1),
    )
    assert answers[4:] == [
        undone("ship"),
        places(cellar=1, shelf=1),
        shown(1, "ann", entry("tea", 2)),
        shipped(part("tea", "cellar", 1), part("tea", "shelf", 1)),
    ]


def test_undo_takes_back_a_cancellation():
    answers = run(order("ann", entry("tea", 1)), cancel(1), UNDO, show(1), UNDO, UNDO)
    assert answers[2:] == [
        undone("cancel"),
        shown(1, "ann", entry("tea", 1)),
        undone("order"),
        NOTHING,
    ]
