"""Tests of orders, talking to the program as a user does."""

import pytest

from test_main import (
    NOTHING_TO_UNDO, UNDO, ask_stock, receive, run, stock_answer, undone)


def order(customer, *lines):
    return {"do": "order", "customer": customer,
            "lines": [line(item, count) for item, count in lines]}


def line(item, count):
    return {"item": item, "count": count}


def show(number):
    return {"do": "show-order", "order": number}


def numbered(number):
    return {"ok": {"order": number}}


def shown(number, customer, *lines, state="open"):
    return {"ok": {
        "order": number, "customer": customer, "state": state,
        "lines": [{**line(item, count), "price": 0, "amount": 0}
                  for item, count in lines],
        "amount": 0,
    }}


UNKNOWN = {"error": "unknown-order"}


def test_orders_are_numbered_from_one_and_shown_as_open():
    answers = run(
        order("ann", ("tea", 2)), order("bob", ("jam", 1)), show(1), show(2))
    assert answers == [
        numbered(1), numbered(2),
        shown(1, "ann", ("tea", 2)), shown(2, "bob", ("jam", 1))]


def test_lines_of_one_item_are_joined_at_the_first_position():
    answers = run(
        order(" Ann", ("tea", 1000000), ("jam", 1), ("TEA ", 1000000)),
        show(1))
    assert answers[-1] == shown(1, "ann", ("tea", 2000000), ("jam", 1))


def test_an_order_leaves_the_stock_and_may_exceed_it():
    answers = run(
        receive("tea", "shelf", 1), order("ann", ("tea", 5)), ask_stock("tea"))
    assert answers[1:] == [numbered(1), stock_answer(("shelf", 1))]


@pytest.mark.parametrize("number", [0, 2, -1, "1", 1.0, True, None, [1], {}])
def test_anything_but_the_number_of_an_order_is_unknown(number):
    assert run(order("ann", ("tea", 1)), show(number))[-1] == UNKNOWN


def test_a_missing_number_is_unknown():
    answers = run(order("ann", ("tea", 1)), {"do": "show-order"})
    assert answers[-1] == UNKNOWN


@pytest.mark.parametrize("request_, expected", [
    (order("1", ("!", 0)), {"error": "bad-name", "field": "customer"}),
    (order("ann"), {"error": "bad-list", "field": "lines"}),
    (order("ann", ("tea", 1), ("!", 0)),
     {"error": "bad-name", "field": "item", "line": 2}),
    (order("ann", ("tea", 1), ("tea", 0)),
     {"error": "bad-count", "field": "count", "line": 2}),
])
def test_a_wrong_order_is_refused_and_takes_no_number(request_, expected):
    answers = run(request_, show(1), order("ann", ("tea", 1)))
    assert answers == [expected, UNKNOWN, numbered(1)]


def test_undo_takes_back_an_order_and_frees_its_number():
    answers = run(
        order("ann", ("tea", 1)), order("bob", ("jam", 1)),
        show(2), {"do": "undo"}, show(2), show(1),
        order("cid", ("tea", 3)), show(2))
    assert answers[3:] == [
        undone("order"), UNKNOWN, shown(1, "ann", ("tea", 1)),
        numbered(2), shown(2, "cid", ("tea", 3))]


def ship(number):
    return {"do": "ship", "order": number}


def cancel(number):
    return {"do": "cancel", "order": number}


def shipped(*taken):
    return {"ok": {"taken": [
        {"item": item, "place": place, "count": count}
        for item, place, count in taken]}}


def short_of(item, have):
    return {"error": "not-enough", "item": item, "have": have}


def not_open(state):
    return {"error": "not-open", "state": state}


def test_ship_takes_line_by_line_from_the_fewest_pieces_on():
    answers = run(
        receive("tea", "shelf", 3), receive("tea", "a1", 1),
        receive("tea", "a-z", 2), receive("jam", "shelf", 1),
        order("ann", ("tea", 4), ("jam", 1)),
        ship(1), ask_stock("tea"), ask_stock("jam"), show(1))
    assert answers[5:] == [
        shipped(("tea", "a1", 1), ("tea", "a-z", 2), ("tea", "shelf", 1),
                ("jam", "shelf", 1)),
        stock_answer(("shelf", 2)), stock_answer(),
        shown(1, "ann", ("tea", 4), ("jam", 1), state="shipped")]


def test_ship_empties_the_small_remainder_first():
    answers = run(
        receive("tea", "cellar", 5), receive("tea", "shelf", 2),
        order("ann", ("tea", 3)), ship(1), ask_stock("tea"))
    assert answers[3:] == [
        shipped(("tea", "shelf", 2), ("tea", "cellar", 1)),
        stock_answer(("cellar", 4))]


def test_ship_takes_places_with_equally_many_by_character_codes():
    answers = run(
        receive("tea", "shelf", 2), receive("tea", "a1", 2),
        receive("tea", "a-z", 2), receive("tea", "attic", 1),
        order("ann", ("tea", 7)), ship(1))
    assert answers[-1] == shipped(
        ("tea", "attic", 1), ("tea", "a-z", 2), ("tea", "a1", 2),
        ("tea", "shelf", 2))


def test_ship_orders_the_places_anew_for_each_item():
    answers = run(
        receive("tea", "cellar", 1), receive("tea", "shelf", 2),
        receive("jam", "cellar", 2), receive("jam", "shelf", 1),
        order("ann", ("tea", 2), ("jam", 2)), ship(1))
    assert answers[-1] == shipped(
        ("tea", "cellar", 1), ("tea", "shelf", 1),
        ("jam", "shelf", 1), ("jam", "cellar", 1))


def test_ship_leaves_places_it_does_not_need():
    answers = run(
        receive("tea", "cellar", 2), receive("tea", "shelf", 2),
        order("ann", ("tea", 2)), ship(1), ask_stock("tea"))
    assert answers[3:] == [
        shipped(("tea", "cellar", 2)), stock_answer(("shelf", 2))]


def test_ship_refuses_the_first_short_line_and_changes_nothing():
    answers = run(
        receive("tea", "shelf", 5), receive("jam", "attic", 1),
        receive("jam", "shelf", 1),
        order("ann", ("tea", 5), ("jam", 3), ("oil", 1)),
        ship(1), ask_stock("tea"), show(1), UNDO)
    assert answers[4:] == [
        short_of("jam", 2), stock_answer(("shelf", 5)),
        shown(1, "ann", ("tea", 5), ("jam", 3), ("oil", 1)),
        undone("order")]


def test_an_item_never_received_has_zero():
    assert run(order("ann", ("tea", 1)), ship(1))[-1] == short_of("tea", 0)


def test_cancel_keeps_the_order_and_the_stock():
    answers = run(
        receive("tea", "shelf", 1), order("ann", ("tea", 1)), cancel(1),
        show(1), ask_stock("tea"), order("bob", ("tea", 1)))
    assert answers[2:] == [
        numbered(1), shown(1, "ann", ("tea", 1), state="cancelled"),
        stock_answer(("shelf", 1)), numbered(2)]


@pytest.mark.parametrize("close, state", [
    (ship, "shipped"), (cancel, "cancelled")])
@pytest.mark.parametrize("again", [ship, cancel])
def test_an_order_that_is_not_open_is_refused(close, state, again):
    # The stock is empty at the second call: not-open comes before not-enough.
    answers = run(
        receive("tea", "shelf", 1), order("ann", ("tea", 1)), close(1),
        again(1), UNDO, show(1))
    assert answers[3] == not_open(state)
    assert answers[5] == shown(1, "ann", ("tea", 1))


@pytest.mark.parametrize("command", [ship, cancel])
@pytest.mark.parametrize("number", [0, 2, "1", 1.0, True, None, [1], {}])
def test_ship_and_cancel_refuse_an_unknown_number(command, number):
    answers = run(order("ann", ("tea", 1)), command(number), UNDO, UNDO)
    assert answers[1:] == [UNKNOWN, undone("order"), NOTHING_TO_UNDO]


def test_undo_of_ship_restores_stock_and_state_in_one_step():
    answers = run(
        receive("tea", "cellar", 1), receive("tea", "shelf", 1),
        order("ann", ("tea", 2)), ship(1), UNDO, ask_stock("tea"), show(1))
    assert answers[4:] == [
        undone("ship"), stock_answer(("cellar", 1), ("shelf", 1)),
        shown(1, "ann", ("tea", 2))]


def test_undo_of_cancel_opens_the_order_again():
    answers = run(order("ann", ("tea", 1)), cancel(1), UNDO, show(1))
    assert answers[2:] == [undone("cancel"), shown(1, "ann", ("tea", 1))]
