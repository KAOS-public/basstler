"""Tests shipping and cancelling orders."""

import pytest

from test_delivery import UNDO, entry
from test_orders import UNKNOWN, order, placed, show
from test_program import receive, run, stock, stock_answer
from test_undo import NOTHING, undone


def ship(number):
    return {"do": "ship", "order": number}


def cancel(number):
    return {"do": "cancel", "order": number}


def part(item, place, count):
    return {"item": item, "place": place, "count": count}


def taken(*parts):
    return {"ok": {"taken": list(parts)}}


def not_enough(item, have):
    return {"error": "not-enough", "item": item, "have": have}


def not_open(state):
    return {"error": "not-open", "state": state}


def state_of(answer):
    return answer["ok"]["state"]


def test_ship_goes_line_by_line_through_the_places_fewest_first():
    answers = run(
        receive("tea", "shelf", 3),
        receive("tea", "cellar", 1),
        receive("tea", "shelf-2", 4),
        receive("jam", "attic", 2),
        order("ann", entry("tea", 5), entry("jam", 2)),
        ship(1),
        show(1),
        stock("tea"),
        stock("jam"),
    )
    assert answers[5] == taken(
        part("tea", "cellar", 1), part("tea", "shelf", 3),
        part("tea", "shelf-2", 1), part("jam", "attic", 2))
    assert state_of(answers[6]) == "shipped"
    assert answers[7:] == [stock_answer(("shelf-2", 3)), stock_answer()]


def test_ship_empties_the_smallest_holding_first():
    answers = run(
        receive("tea", "cellar", 5),
        receive("tea", "shelf", 2),
        order("ann", entry("tea", 3)),
        ship(1),
        stock("tea"),
    )
    assert answers[3:] == [
        taken(part("tea", "shelf", 2), part("tea", "cellar", 1)),
        stock_answer(("cellar", 4)),
    ]


def test_ship_compares_counts_as_numbers_and_ties_by_character_codes():
    answers = run(
        receive("tea", "a", 10),
        receive("tea", "ab", 2),
        receive("tea", "a1", 2),
        receive("tea", "a-b", 2),
        order("ann", entry("tea", 16)),
        ship(1),
    )
    assert answers[-1] == taken(
        part("tea", "a-b", 2), part("tea", "a1", 2),
        part("tea", "ab", 2), part("tea", "a", 10))


def test_ship_counts_only_the_item_of_the_line():
    answers = run(
        receive("tea", "attic", 1),
        receive("jam", "attic", 9),
        receive("tea", "shelf", 2),
        receive("jam", "shelf", 3),
        order("ann", entry("tea", 2), entry("jam", 4)),
        ship(1),
    )
    assert answers[-1] == taken(
        part("tea", "attic", 1), part("tea", "shelf", 1),
        part("jam", "shelf", 3), part("jam", "attic", 1))


def test_ship_passes_over_emptied_places_and_stops_when_filled():
    answers = run(
        receive("tea", "attic", 1),
        {"do": "take", "item": "tea", "place": "attic", "count": 1},
        receive("tea", "cellar", 2),
        receive("tea", "shelf", 2),
        order("ann", entry("tea", 2)),
        ship(1),
    )
    assert answers[-1] == taken(part("tea", "cellar", 2))


def test_ship_names_the_first_short_line_and_changes_nothing():
    answers = run(
        receive("tea", "shelf", 5),
        receive("jam", "shelf", 1),
        receive("jam", "cellar", 1),
        order("ann", entry("tea", 5), entry("jam", 3), entry("ale", 1)),
        ship(1),
        show(1),
        stock("tea"),
        UNDO,
    )
    assert answers[4] == not_enough("jam", 2)
    assert state_of(answers[5]) == "open"
    assert answers[6:] == [stock_answer(("shelf", 5)), undone("order")]


def test_cancel_keeps_the_order_and_the_stock():
    answers = run(
        receive("tea", "shelf", 1),
        order("ann", entry("tea", 1)),
        cancel(1),
        show(1),
        stock("tea"),
        order("bob", entry("tea", 1)),
    )
    assert answers[2] == {"ok": {"order": 1}}
    assert state_of(answers[3]) == "cancelled"
    assert answers[4:] == [stock_answer(("shelf", 1)), placed(2)]


@pytest.mark.parametrize("close, state", [
    (ship, "shipped"), (cancel, "cancelled")])
@pytest.mark.parametrize("again", [ship, cancel])
def test_order_that_is_not_open(close, state, again):
    # No tea is left after shipping: not-open comes before not-enough.
    answers = run(
        receive("tea", "shelf", 1),
        order("ann", entry("tea", 1)),
        close(1),
        again(1),
        UNDO,
        show(1),
    )
    assert answers[3] == not_open(state)
    assert state_of(answers[5]) == "open"


@pytest.mark.parametrize("request_", [ship, cancel])
@pytest.mark.parametrize("number", ["1", 1.0, True, None, 0, 2, [1]])
def test_unknown_order(request_, number):
    answers = run(order("ann", entry("tea", 1)), request_(number))
    assert answers[1] == UNKNOWN


@pytest.mark.parametrize("do", ["ship", "cancel"])
def test_missing_order(do):
    assert run({"do": do}, UNDO) == [UNKNOWN, NOTHING]
