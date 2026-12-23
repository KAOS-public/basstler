"""The shopping list: the command needed."""

from test_delivery import entry
from test_kits import build, recipe
from test_main import receive, run, take
from test_minimum import minimum
from test_orders import order
from test_redo import REDO
from test_returns import give_back
from test_shipping import cancel, ship
from test_undo import NOTHING, UNDO, undone

NEEDED = {"do": "needed"}


def to_buy(*rows):
    return {
        "ok": [
            {"item": item, "buy": buy, "orders": list(numbers)}
            for item, buy, *numbers in rows
        ]
    }


def last(*requests):
    return run(*requests)[-1]


def test_the_example():
    answer = last(
        order("ann", entry("tea", 1)),
        order("bob", entry("milk", 1)),
        order("cid", entry("tea", 2)),
        cancel(2),
        minimum("tea", 1),
        minimum("jam", 3),
        NEEDED,
    )
    assert answer == to_buy(("jam", 3), ("tea", 4, 1, 3))


def test_nothing_needed():
    assert run(NEEDED) == [to_buy()]
    assert last(receive("tea", "shelf", 1), NEEDED) == to_buy()


def test_total_of_all_places_is_subtracted():
    setup = [
        receive("tea", "shelf", 2),
        receive("tea", "cellar", 3),
        order("ann", entry("tea", 4)),
    ]
    assert last(*setup, minimum("tea", 1), NEEDED) == to_buy()
    assert last(*setup, minimum("tea", 2), NEEDED) == to_buy(("tea", 1, 1))


def test_lines_for_one_item_name_the_order_once():
    answer = last(order("ann", entry("tea", 1), entry("TEA ", 2)), NEEDED)
    assert answer == to_buy(("tea", 3, 1))


def test_only_open_orders_count():
    answer = last(
        receive("tea", "shelf", 1),
        order("ann", entry("tea", 1)),
        order("bob", entry("tea", 5)),
        order("cid", entry("tea", 2)),
        ship(1),
        cancel(2),
        NEEDED,
    )
    assert answer == to_buy(("tea", 2, 3))


def test_returned_pieces_are_in_stock_again():
    answer = last(
        receive("tea", "shelf", 2),
        order("ann", entry("tea", 2)),
        ship(1),
        minimum("tea", 3),
        give_back(1, "tea", 1, "shelf"),
        NEEDED,
    )
    assert answer == to_buy(("tea", 2))


def test_removed_minimum():
    assert last(minimum("tea", 3), minimum("tea", 0), NEEDED) == to_buy()


def test_sorted_by_character_codes():
    names = ["b", "a2", "a10", "a-z", "a"]
    answer = last(*(minimum(name, 1) for name in names), NEEDED)
    assert answer == to_buy(*((name, 1) for name in ["a", "a-z", "a10", "a2", "b"]))


def test_kit_is_like_any_item():
    setup = [recipe("set", entry("tea", 2)), order("ann", entry("set", 1))]
    assert last(*setup, receive("tea", "shelf", 2), NEEDED) == to_buy(("set", 1, 1))
    built = [receive("tea", "shelf", 2), build("set", "shelf", 1)]
    assert last(*setup, *built, NEEDED) == to_buy()


def test_needed_is_not_a_change_and_follows_undo_and_redo():
    answers = run(
        order("ann", entry("tea", 1)),
        NEEDED,
        UNDO,
        NEEDED,
        REDO,
        NEEDED,
        UNDO,
        UNDO,
    )
    listed = to_buy(("tea", 1, 1))
    assert answers[1:4] == [listed, undone("order"), to_buy()]
    assert answers[5:] == [listed, undone("order"), NOTHING]


def test_extra_fields_are_ignored():
    assert last(take("tea", "shelf", 1), {**NEEDED, "item": "?"}) == to_buy()
