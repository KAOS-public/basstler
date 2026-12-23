"""Tests setting prices and the amounts of orders."""

import pytest

from test_delivery import UNDO, bad, entry
from test_orders import order, show
from test_program import run


def price(item, cents):
    return {"do": "price", "item": item, "price": cents}


def priced(item, cents):
    return {"ok": {"item": item, "price": cents}}


def line(item, count, cents):
    return {"item": item, "count": count, "price": cents,
            "amount": count * cents}


def amounts_of(reply):
    """Return the lines and the amount of a show-order answer."""
    return reply["ok"]["lines"], reply["ok"]["amount"]


def test_price_answers_with_the_stored_name():
    assert run(price(" Tea", 250)) == [priced("tea", 250)]


def test_order_shows_prices_and_amounts():
    answers = run(
        price("tea", 250), price("jam", 399),
        order("ann", entry("tea", 2), entry("ale", 4), entry("jam", 1),
              entry("TEA", 1)),
        show(1))
    assert amounts_of(answers[-1]) == (
        [line("tea", 3, 250), line("ale", 4, 0), line("jam", 1, 399)], 1149)


def test_large_amounts_are_exact():
    answers = run(
        price("tea", 1_000_000),
        order("ann", entry("tea", 1_000_000), entry("tea", 1_000_000)),
        show(1))
    assert answers[-1]["ok"]["amount"] == 2 * 10 ** 12


def test_new_price_counts_only_for_later_orders():
    answers = run(
        order("ann", entry("tea", 1)),
        price("tea", 100),
        order("ann", entry("tea", 1)),
        price("tea", 300),
        order("ann", entry("tea", 1)),
        show(1), show(2), show(3))
    assert [amounts_of(reply)[1] for reply in answers[-3:]] == [0, 100, 300]


def test_undo_brings_back_the_old_price_but_keeps_orders():
    answers = run(
        price("tea", 100), price("tea", 300), UNDO,
        order("ann", entry("tea", 1)),
        UNDO, UNDO,
        order("ann", entry("tea", 1)),
        show(1))
    assert answers[2] == {"ok": {"undone": "price"}}
    assert answers[4:6] == [
        {"ok": {"undone": "order"}}, {"ok": {"undone": "price"}}]
    assert amounts_of(answers[-1]) == ([line("tea", 1, 0)], 0)


@pytest.mark.parametrize("cents", [
    None, 0, -1, 1_000_001, 2.0, "250", True])
def test_wrong_price_changes_nothing(cents):
    answers = run(
        price("tea", 100), price("tea", cents),
        order("ann", entry("tea", 1)), show(1), UNDO, UNDO, UNDO)
    assert answers[1] == bad("bad-count", "price")
    assert amounts_of(answers[3])[1] == 100
    assert answers[-1] == {"error": "nothing-to-undo"}


def test_wrong_item_is_reported_before_wrong_price():
    assert run(price("?", 0)) == [bad("bad-name", "item")]
