"""Tests of prices and of the amounts of orders."""

import pytest

from test_main import UNDO, receive, run, undone
from test_orders import cancel, numbered, order, ship, show


def price(item, cents):
    return {"do": "price", "item": item, "price": cents}


def priced(item, cents):
    return {"ok": {"item": item, "price": cents}}


def amounts(answer):
    """Return (item, count, price, amount) of each line and the order amount."""
    shown = answer["ok"]
    lines = [(line["item"], line["count"], line["price"], line["amount"])
             for line in shown["lines"]]
    return lines, shown["amount"]


def test_the_example_of_the_requirement():
    answers = run(price("tea", 250), order("ann", ("tea", 2)), show(1))
    assert answers == [priced("tea", 250), numbered(1), {"ok": {
        "order": 1, "customer": "ann", "state": "open",
        "lines": [{"item": "tea", "count": 2, "price": 250, "amount": 500}],
        "amount": 500}}]


def test_the_order_amount_sums_joined_lines_and_unpriced_items_cost_0():
    answers = run(
        price(" Tea", 250), price("jam", 100),
        order("ann", ("tea", 1), ("oil", 4), ("jam", 3), ("TEA", 2)), show(1))
    assert answers[0] == priced("tea", 250)
    assert amounts(answers[-1]) == (
        [("tea", 3, 250, 750), ("oil", 4, 0, 0), ("jam", 3, 100, 300)], 1050)


def test_an_order_keeps_its_prices():
    answers = run(
        price("tea", 250), order("ann", ("tea", 2), ("jam", 1)),
        price("tea", 300), price("jam", 100), show(1),
        order("bob", ("tea", 2)), show(2))
    assert amounts(answers[4]) == (
        [("tea", 2, 250, 500), ("jam", 1, 0, 0)], 500)
    assert amounts(answers[-1]) == ([("tea", 2, 300, 600)], 600)


@pytest.mark.parametrize("close", [ship, cancel])
def test_closing_an_order_keeps_its_prices(close):
    answers = run(
        receive("tea", "shelf", 2), price("tea", 250),
        order("ann", ("tea", 2)), price("tea", 300), close(1), show(1))
    assert amounts(answers[-1]) == ([("tea", 2, 250, 500)], 500)


def test_undo_takes_back_one_price_at_a_time():
    answers = run(
        price("tea", 250), price("tea", 300), UNDO,
        order("ann", ("tea", 1)), show(1), UNDO, UNDO,
        order("ann", ("tea", 1)), show(1))
    assert answers[2] == undone("price")
    assert amounts(answers[4]) == ([("tea", 1, 250, 250)], 250)
    assert answers[6] == undone("price")
    assert amounts(answers[-1]) == ([("tea", 1, 0, 0)], 0)


@pytest.mark.parametrize("cents", [0, -1, 1_000_001, 1.0, "1", True, None])
def test_a_wrong_price_is_refused(cents):
    assert run(price("tea", cents)) == [
        {"error": "bad-count", "field": "price"}]


def test_the_name_is_checked_before_the_price():
    assert run(price("!", 0), price("tea", 1_000_000)) == [
        {"error": "bad-name", "field": "item"}, priced("tea", 1_000_000)]
