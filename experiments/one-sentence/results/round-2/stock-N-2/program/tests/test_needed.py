"""Tests of the shopping list."""

from test_main import UNDO, receive, run
from test_minimum import minimum, order

NEEDED = {"do": "needed"}
REDO = {"do": "redo"}


def needed(*requests):
    """Return the shopping list after the requests."""
    return run(*requests, NEEDED)[-1]["ok"]


def entry(item, buy, *orders):
    return {"item": item, "buy": buy, "orders": list(orders)}


def test_the_example_of_the_requirement():
    assert run(
        minimum("jam", 3),
        receive("tea", "shelf", 1),
        order(("tea", 2)),
        order(("coffee", 1)),
        order(("tea", 3)),
        receive("coffee", "shelf", 1),
        NEEDED,
    )[-1] == {"ok": [entry("jam", 3), entry("tea", 4, 1, 3)]}


def test_nothing_is_needed_at_the_start():
    assert run(NEEDED) == [{"ok": []}]


def test_orders_and_minimum_add_up_over_all_places():
    assert needed(
        receive("tea", "shelf", 2),
        receive("tea", "cellar", 3),
        minimum("tea", 4),
        order(("tea", 6)),
    ) == [entry("tea", 5, 1)]


def test_an_item_with_just_enough_pieces_is_not_listed():
    assert needed(
        receive("tea", "shelf", 5),
        minimum("tea", 2),
        order(("tea", 3)),
    ) == []


def test_a_removed_minimum_is_not_needed():
    assert needed(minimum("tea", 2), minimum("tea", 0)) == []


def test_items_are_sorted_by_name():
    assert needed(order(("tea", 1), ("a1", 1), ("a-b", 1))) == [
        entry("a-b", 1, 1), entry("a1", 1, 1), entry("tea", 1, 1)]


def test_only_open_orders_count():
    assert needed(
        receive("tea", "shelf", 1),
        order(("tea", 1)),
        order(("tea", 2)),
        order(("tea", 4)),
        {"do": "ship", "order": 1},
        {"do": "cancel", "order": 2},
    ) == [entry("tea", 4, 3)]


def test_every_open_order_with_the_item_is_named_even_if_stock_covers_some():
    assert needed(
        receive("tea", "shelf", 3),
        order(("tea", 2), ("tea", 1)),
        order(("tea", 1)),
    ) == [entry("tea", 1, 1, 2)]


def test_parts_of_a_kit_are_not_listed_because_of_it():
    assert needed(
        {"do": "recipe", "kit": "box",
         "parts": [{"item": "tea", "count": 2}]},
        receive("tea", "shelf", 10),
        order(("box", 1)),
    ) == [entry("box", 1, 1)]


def test_asking_is_not_a_change():
    answers = run(
        minimum("tea", 2), UNDO, NEEDED, REDO, NEEDED, UNDO)
    assert answers[2] == {"ok": []}
    assert answers[3] == {"ok": {"redone": "minimum"}, "low": ["tea"]}
    assert answers[4] == {"ok": [entry("tea", 2)]}
    assert answers[5] == {"ok": {"undone": "minimum"}}


def test_undo_and_redo_of_an_order_change_the_list():
    requests = (order(("tea", 1)), order(("tea", 2)), UNDO)
    assert needed(*requests) == [entry("tea", 1, 1)]
    assert needed(*requests, REDO) == [entry("tea", 3, 1, 2)]
