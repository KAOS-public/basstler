"""Tests of returned goods, talking to the program as a user does."""

import pytest

from test_main import UNDO, ask_stock, receive, run, stock_answer, undone
from test_orders import UNKNOWN, cancel, order, ship, show, shown


def give_back(number, item, count, place):
    return {"do": "return", "order": number, "item": item, "count": count,
            "place": place}


def left(count):
    return {"ok": {"left": count}}


def too_many(count):
    return {"error": "too-many", "left": count}


def limit(place, count):
    return {"do": "limit", "place": place, "count": count}


# Leaves no stock and order 1, shipped, with 3 tea.
SHIPPED = (receive("tea", "shelf", 3), order("ann", ("tea", 3)), ship(1))


def after_shipping(*requests):
    return run(*SHIPPED, *requests)[len(SHIPPED):]


def test_return_puts_pieces_into_any_place_and_counts_down():
    answers = after_shipping(
        give_back(1, " TEA", 2, "Attic "), give_back(1, "tea", 2, "shelf"),
        give_back(1, "tea", 1, "shelf"), give_back(1, "tea", 1, "shelf"),
        ask_stock("tea"), show(1))
    assert answers == [
        left(1), too_many(1), left(0), too_many(0),
        stock_answer(("attic", 2), ("shelf", 1)),
        shown(1, "ann", ("tea", 3), state="shipped")]


def test_joined_lines_can_be_returned_together():
    answers = run(
        receive("tea", "shelf", 3), order("ann", ("tea", 1), ("tea", 2)),
        ship(1), give_back(1, "tea", 3, "shelf"))
    assert answers[-1] == left(0)


def test_each_order_and_item_is_counted_alone():
    answers = run(
        receive("tea", "shelf", 2), receive("jam", "shelf", 1),
        order("ann", ("tea", 1), ("jam", 1)), order("bob", ("tea", 1)),
        ship(1), ship(2),
        give_back(1, "tea", 1, "shelf"), give_back(1, "jam", 1, "shelf"),
        give_back(2, "tea", 1, "shelf"))
    assert answers[-3:] == [left(0), left(0), left(0)]


def test_an_item_not_in_the_order_has_zero_left():
    assert after_shipping(give_back(1, "jam", 1, "shelf")) == [too_many(0)]


@pytest.mark.parametrize("number", [0, 2, "1", 1.0, True, None, [1]])
def test_an_unknown_number_is_refused(number):
    assert after_shipping(give_back(number, "tea", 9, "shelf")) == [UNKNOWN]


@pytest.mark.parametrize("close, state", [([], "open"), ([cancel(1)], "cancelled")])
def test_an_order_that_is_not_shipped_is_refused(close, state):
    answers = run(
        order("ann", ("tea", 1)), *close, give_back(1, "jam", 9, "shelf"))
    assert answers[-1] == {"error": "not-shipped", "state": state}


@pytest.mark.parametrize("wrong, error, field", [
    ({"item": "!", "count": 0}, "bad-name", "item"),
    ({"count": 0, "place": "!"}, "bad-count", "count"),
    ({"place": "!"}, "bad-name", "place"),
])
def test_wrong_fields_come_before_the_order(wrong, error, field):
    request = {**give_back(9, "tea", 1, "shelf"), **wrong}
    assert run(request) == [{"error": error, "field": field}]


def test_a_full_place_refuses_and_counts_nothing_as_returned():
    answers = after_shipping(
        limit("shelf", 1), give_back(1, "tea", 2, "shelf"),
        give_back(1, "tea", 3, "attic"))
    assert answers[1:] == [{"error": "place-full", "room": 1}, left(0)]


def test_too_many_comes_before_a_full_place():
    answers = after_shipping(
        limit("shelf", 1), give_back(1, "tea", 4, "shelf"))
    assert answers[-1] == too_many(3)


def test_undo_takes_back_stock_and_returned_count():
    answers = after_shipping(
        give_back(1, "tea", 1, "shelf"), give_back(1, "tea", 2, "shelf"),
        UNDO, ask_stock("tea"), give_back(1, "tea", 3, "shelf"))
    assert answers[2:] == [
        undone("return"), stock_answer(("shelf", 1)), too_many(2)]


def test_a_return_and_its_undo_change_which_items_are_low():
    answers = after_shipping(
        {"do": "minimum", "item": "tea", "count": 1},
        give_back(1, "tea", 1, "shelf"), UNDO)
    assert answers[1:] == [left(2), {**undone("return"), "low": ["tea"]}]
