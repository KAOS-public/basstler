"""Tests of the quantity discount."""

import pytest

from test_main import UNDO, receive, run, undone
from test_orders import cancel, order, ship, show
from test_prices import amounts, price

REDO = {"do": "redo"}


def discount(item, least, percent):
    return {"do": "discount", "item": item, "from": least, "percent": percent}


def discounted(item, least, percent):
    return {"ok": {"item": item, "from": least, "percent": percent}}


def test_the_examples_of_the_requirement():
    answers = run(
        discount(" Tea", 10, 15), price("tea", 33),
        order("ann", ("tea", 11)), show(1))
    assert answers[0] == discounted("tea", 10, 15)
    assert answers[-1]["ok"]["lines"] == [
        {"item": "tea", "count": 11, "price": 33, "amount": 309}]
    assert answers[-1]["ok"]["amount"] == 309


@pytest.mark.parametrize("count, amount", [(9, 900), (10, 500), (11, 550)])
def test_the_discount_starts_at_from_pieces(count, amount):
    answers = run(
        price("tea", 100), discount("tea", 10, 50),
        order("ann", ("tea", count)), show(1))
    assert amounts(answers[-1])[1] == amount


def test_joined_entries_reach_the_discount_but_separate_orders_do_not():
    answers = run(
        price("tea", 100), discount("tea", 4, 25),
        order("ann", ("tea", 2), ("TEA", 2)), show(1),
        order("ann", ("tea", 2)), order("ann", ("tea", 2)), show(3))
    assert amounts(answers[3]) == ([("tea", 4, 100, 300)], 300)
    assert amounts(answers[-1]) == ([("tea", 2, 100, 200)], 200)


@pytest.mark.parametrize("cents, percent, amount", [
    (1, 50, 1),    # 0.5
    (5, 50, 3),    # 2.5, which round() would take down
    (1, 51, 0),    # 0.49
    (50, 99, 1),   # 0.5
    (250, 100, 0),
])
def test_half_a_cent_is_rounded_upwards(cents, percent, amount):
    answers = run(
        price("tea", cents), discount("tea", 1, percent),
        order("ann", ("tea", 1)), show(1))
    assert amounts(answers[-1])[1] == amount


def test_the_order_amount_sums_the_rounded_lines():
    answers = run(
        price("tea", 1), price("jam", 1),
        discount("tea", 1, 50), discount("jam", 1, 50),
        order("ann", ("tea", 1), ("jam", 1)), show(1))
    assert amounts(answers[-1])[1] == 2


def test_a_new_discount_replaces_the_old_one_and_0_removes_it():
    answers = run(
        price("tea", 100), discount("tea", 1, 50), discount("tea", 5, 10),
        order("ann", ("tea", 2)), show(1),
        discount("tea", 1, 0), order("ann", ("tea", 9)), show(2))
    assert amounts(answers[4])[1] == 200
    assert answers[5] == discounted("tea", 1, 0)
    assert amounts(answers[-1])[1] == 900


@pytest.mark.parametrize("close", [ship, cancel])
def test_an_order_keeps_its_discounts(close):
    answers = run(
        receive("tea", "shelf", 2), price("tea", 100),
        order("ann", ("tea", 2)), discount("tea", 1, 50),
        order("bob", ("tea", 2)), discount("tea", 1, 0),
        close(1), show(1), show(2))
    assert amounts(answers[-2])[1] == 200
    assert amounts(answers[-1])[1] == 100


def test_undo_and_redo_of_a_discount():
    buy = order("ann", ("tea", 1))
    answers = run(
        price("tea", 100), discount("tea", 1, 50), discount("tea", 1, 10),
        UNDO, REDO, buy, show(1),
        UNDO, UNDO, buy, show(1),
        UNDO, UNDO, buy, show(1))
    assert answers[3:5] == [undone("discount"), {"ok": {"redone": "discount"}}]
    assert amounts(answers[6])[1] == 90
    assert amounts(answers[10])[1] == 50
    assert amounts(answers[14])[1] == 100


@pytest.mark.parametrize("field, value", [
    ("from", 0), ("from", 1_000_001), ("from", "1"), ("from", None),
    ("percent", -1), ("percent", 101), ("percent", 5.0), ("percent", True),
])
def test_wrong_numbers_are_refused(field, value):
    request = {**discount("tea", 1, 1), field: value}
    assert run(request) == [{"error": "bad-count", "field": field}]


def test_the_first_wrong_field_is_reported():
    assert run(discount("!", 0, 101), discount("tea", 0, 101)) == [
        {"error": "bad-name", "field": "item"},
        {"error": "bad-count", "field": "from"},
    ]


def test_the_bounds_themselves_are_allowed():
    assert run(discount("tea", 1_000_000, 100)) == [
        discounted("tea", 1_000_000, 100)]
