"""Quantity discounts: the command discount and what it does to amounts."""

import pytest
from test_delivery import entry
from test_main import bad_count, bad_name, receive, run
from test_orders import order, priced, show
from test_prices import price, shown_priced
from test_redo import REDO, redone
from test_undo import NOTHING, UNDO, undone


def discount(item, least, percent):
    return {"do": "discount", "item": item, "from": least, "percent": percent}


def given(item, least, percent):
    return {"ok": {"item": item, "from": least, "percent": percent}}


def line(item, count, cents, amount):
    return {**priced(entry(item, count), cents), "amount": amount}


def amount_of(count, cents, *changes):
    """Return the amount of an order for tea made after the changes."""
    answers = run(
        price("tea", cents), *changes, order("ann", entry("tea", count)), show(1)
    )
    return answers[-1]["ok"]["amount"]


def test_the_examples():
    answers = run(
        discount(" Tea ", 10, 15),
        price("tea", 33),
        order("ann", entry("tea", 11)),
        show(1),
    )
    assert answers[0] == given("tea", 10, 15)
    assert answers[-1] == shown_priced(309, line("tea", 11, 33, 309))


@pytest.mark.parametrize("count, amount", [(9, 900), (10, 500), (11, 550)])
def test_the_discount_starts_at_from(count, amount):
    assert amount_of(count, 100, discount("tea", 10, 50)) == amount


@pytest.mark.parametrize(
    "cents, percent, amount",
    [
        (1, 50, 1),  # 0.5
        (5, 50, 3),  # 2.5: not to the even number
        (1, 51, 0),  # 0.49
        (1, 49, 1),  # 0.51
        (1_000_000, 100, 0),
        (33, 0, 33),
    ],
)
def test_rounding_and_bounds_of_percent(cents, percent, amount):
    assert amount_of(1, cents, discount("tea", 1, percent)) == amount


def test_joined_entries_count_together_and_lines_are_rounded_each():
    answers = run(
        price("tea", 1),
        price("jam", 1),
        discount("tea", 2, 50),
        discount("jam", 1, 50),
        order("ann", entry("tea", 1), entry("jam", 1), entry(" TEA", 2)),
        show(1),
    )
    assert answers[-1] == shown_priced(3, line("tea", 3, 1, 2), line("jam", 1, 1, 1))


def test_a_discount_is_for_its_item_only():
    assert amount_of(5, 100, discount("jam", 1, 50)) == 500


def test_a_new_discount_replaces_the_old_one():
    old = discount("tea", 2, 50)
    assert amount_of(5, 100, old, discount("tea", 6, 10)) == 500
    assert amount_of(6, 100, old, discount("tea", 6, 10)) == 540


def test_percent_zero_removes_the_discount():
    assert amount_of(5, 100, discount("tea", 2, 50), discount("tea", 2, 0)) == 500


@pytest.mark.parametrize(
    "later", [discount("tea", 1, 90), discount("tea", 1, 0), price("tea", 7)]
)
def test_an_order_keeps_its_discounts(later):
    answers = run(
        price("tea", 100),
        discount("tea", 2, 50),
        order("ann", entry("tea", 2)),
        later,
        show(1),
    )
    assert answers[-1] == shown_priced(100, line("tea", 2, 100, 100))


def test_a_later_discount_leaves_an_order_alone():
    answers = run(
        price("tea", 100),
        order("ann", entry("tea", 2)),
        discount("tea", 1, 50),
        receive("tea", "shelf", 2),
        {"do": "ship", "order": 1},
        show(1),
    )
    assert answers[-1] == shown_priced(200, line("tea", 2, 100, 200), state="shipped")


def test_undo_and_redo_of_a_discount():
    ordered = order("ann", entry("tea", 2))
    answers = run(
        price("tea", 100),
        discount("tea", 1, 10),
        discount("tea", 1, 50),
        UNDO,
        ordered,
        show(1),
        UNDO,
        UNDO,
        ordered,
        show(1),
        UNDO,
        REDO,
        ordered,
        show(1),
    )
    assert answers[3] == undone("discount")
    assert answers[5]["ok"]["amount"] == 180
    assert answers[7] == undone("discount")
    assert answers[9]["ok"]["amount"] == 200
    assert answers[11] == redone("order")
    assert answers[13]["ok"]["amount"] == 200


def test_redo_brings_a_discount_back():
    answers = run(
        price("tea", 100),
        discount("tea", 1, 10),
        UNDO,
        REDO,
        order("ann", entry("tea", 1)),
        show(1),
    )
    assert answers[3] == redone("discount")
    assert answers[-1]["ok"]["amount"] == 90


@pytest.mark.parametrize(
    "wrong_call, expected",
    [
        (discount("?", 0, -1), bad_name("item")),
        (discount("tea", 0, -1), bad_count("from")),
        (discount("tea", 1_000_001, 5), bad_count("from")),
        (discount("tea", 1, -1), bad_count("percent")),
        (discount("tea", 1, 101), bad_count("percent")),
        (discount("tea", 1, 2.5), bad_count("percent")),
        (discount("tea", 1, True), bad_count("percent")),
        ({"do": "discount", "item": "tea", "from": 1}, bad_count("percent")),
    ],
)
def test_a_wrong_field_changes_nothing(wrong_call, expected):
    assert run(wrong_call, UNDO) == [expected, NOTHING]
