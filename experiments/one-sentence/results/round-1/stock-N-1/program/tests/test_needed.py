"""Tests the shopping list."""

from test_delivery import UNDO, entry
from test_kits import recipe
from test_low import CANCEL, REDO, SHIP, minimum, order
from test_program import receive, run

NEEDED = {"do": "needed"}


def needed(*rows):
    return {"ok": [{"item": item, "buy": buy, "orders": orders}
                   for item, buy, orders in rows]}


def test_nothing_needed():
    answers = run(
        NEEDED, receive("tea", "shelf", 2), minimum("tea", 2),
        receive("jam", "shelf", 1), order(("jam", 1)), NEEDED)
    assert answers[0] == needed()
    assert answers[-1] == needed()


def test_orders_and_minimum_less_the_total_of_all_places():
    answers = run(
        receive("tea", "shelf", 1), receive("tea", "attic", 2),
        minimum("tea", 2), minimum("jam", 3),
        order(("tea", 2), ("tea", 1)), order(("salt", 1)), order(("tea", 2)),
        NEEDED)
    assert answers[-1] == needed(
        ("jam", 3, []), ("salt", 1, [2]), ("tea", 4, [1, 3]))


def test_orders_are_listed_though_the_stock_covers_some_of_them():
    answers = run(
        receive("tea", "shelf", 3), order(("tea", 3)), order(("tea", 1)),
        NEEDED)
    assert answers[-1] == needed(("tea", 1, [1, 2]))


def test_shipped_and_cancelled_orders_do_not_count():
    answers = run(
        receive("tea", "shelf", 1), order(("tea", 1)), SHIP,
        order(("jam", 1)), {**CANCEL, "order": 2}, NEEDED)
    assert answers[-1] == needed()


def test_sorted_by_character_codes():
    answers = run(minimum("a2", 1), minimum("a-z", 1), NEEDED)
    assert answers[-1] == needed(("a-z", 1, []), ("a2", 1, []))


def test_parts_of_a_kit_are_not_listed():
    answers = run(
        recipe("box", entry("tea", 2)), order(("box", 1)), NEEDED,
        receive("tea", "shelf", 2), NEEDED)
    assert answers[2] == needed(("box", 1, [1]))
    assert answers[4] == needed(("box", 1, [1]))


def test_is_not_a_change_for_undo_or_redo():
    answers = run(order(("tea", 1)), UNDO, NEEDED, REDO, NEEDED, UNDO, NEEDED)
    assert answers[2] == needed()
    assert answers[4] == needed(("tea", 1, [1]))
    assert answers[6] == needed()
