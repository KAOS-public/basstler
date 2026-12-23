"""Tests quantity discounts."""

import pytest

from test_delivery import UNDO, bad, entry
from test_orders import order, show
from test_prices import amounts_of, price
from test_program import run

REDO = {"do": "redo"}


def discount(item, least, percent):
    return {"do": "discount", "item": item, "from": least, "percent": percent}


def discounted(item, least, percent):
    return {"ok": {"item": item, "from": least, "percent": percent}}


def line(item, count, cents, amount):
    return {"item": item, "count": count, "price": cents, "amount": amount}


def test_discount_answers_with_the_stored_name():
    assert run(discount(" Tea", 10, 15)) == [discounted("tea", 10, 15)]


@pytest.mark.parametrize("count, amount", [(9, 297), (10, 281), (11, 309)])
def test_discount_holds_from_the_given_count_on(count, amount):
    # 10 pieces: 330 less 15 percent is 280.5, half a cent goes upwards.
    answers = run(
        price("tea", 33), discount("tea", 10, 15),
        order("ann", entry("tea", count)), show(1))
    assert amounts_of(answers[-1]) == (
        [line("tea", count, 33, amount)], amount)


def test_half_a_cent_goes_upwards_also_next_to_an_even_number():
    answers = run(
        price("tea", 5), discount("tea", 1, 50),
        order("ann", entry("tea", 1)), show(1))
    assert amounts_of(answers[-1])[1] == 3


def test_joined_entries_count_together_and_rounded_lines_are_summed():
    answers = run(
        price("tea", 5), price("jam", 5),
        discount("tea", 3, 50), discount("jam", 3, 50),
        order("ann", entry("tea", 2), entry("jam", 3), entry("TEA", 1)),
        show(1))
    assert amounts_of(answers[-1]) == (
        [line("tea", 3, 5, 8), line("jam", 3, 5, 8)], 16)


def test_separate_orders_do_not_count_together():
    answers = run(
        price("tea", 100), discount("tea", 2, 50),
        order("ann", entry("tea", 1)), order("ann", entry("tea", 1)),
        show(1), show(2))
    assert [amounts_of(reply)[1] for reply in answers[-2:]] == [100, 100]


@pytest.mark.parametrize("percent, amount", [(0, 200), (100, 0), (10, 180)])
def test_new_discount_replaces_the_old_one(percent, amount):
    answers = run(
        price("tea", 100), discount("tea", 1, 50),
        discount("tea", 2, percent),
        order("ann", entry("tea", 2)), show(1))
    assert answers[2] == discounted("tea", 2, percent)
    assert amounts_of(answers[-1])[1] == amount


def test_order_keeps_its_discount_through_changes_undo_and_redo():
    answers = run(
        price("tea", 100),
        order("ann", entry("tea", 1)),
        discount("tea", 1, 10),
        order("ann", entry("tea", 1)),
        discount("tea", 1, 20),
        order("ann", entry("tea", 1)),
        show(1), show(2), show(3),
        UNDO, UNDO, show(2),
        order("ann", entry("tea", 1)), show(3),
        UNDO, UNDO, UNDO, REDO, REDO,
        order("ann", entry("tea", 1)), show(3))
    assert [amounts_of(reply)[1] for reply in answers[6:9]] == [100, 90, 80]
    assert amounts_of(answers[11])[1] == 90
    assert amounts_of(answers[13])[1] == 90
    assert amounts_of(answers[-1])[1] == 90


@pytest.mark.parametrize("request_, problem", [
    (discount("?", 0, -1), bad("bad-name", "item")),
    (discount("tea", 0, -1), bad("bad-count", "from")),
    (discount("tea", "tea", 5), bad("bad-count", "from")),
    (discount("tea", 1_000_001, 5), bad("bad-count", "from")),
    (discount("tea", 1, -1), bad("bad-count", "percent")),
    (discount("tea", 1, 101), bad("bad-count", "percent")),
    (discount("tea", 1, 5.0), bad("bad-count", "percent")),
    (discount("tea", 1, None), bad("bad-count", "percent")),
])
def test_wrong_discount_changes_nothing(request_, problem):
    answers = run(
        price("tea", 100), discount("tea", 1, 10), request_,
        order("ann", entry("tea", 1)), show(1), UNDO, UNDO, UNDO, UNDO)
    assert answers[2] == problem
    assert amounts_of(answers[4])[1] == 90
    assert answers[-1] == {"error": "nothing-to-undo"}
