from test_kits import build, recipe
from test_low_stock import minimum
from test_main import UNDO, entry, order, receive, take, undone
from test_redo import REDO, redone
from test_returns import return_
from test_shipping import cancel, ship

NEEDED = {"do": "needed"}


def buy(item, count, *orders):
    return {"item": item, "buy": count, "orders": list(orders)}


def needed(*lines):
    return {"ok": list(lines)}


def test_example_of_the_requirement(ask):
    ask(minimum("jam", 3))
    ask(order("ann", entry("tea", 1)))
    ask(order("bob", entry("milk", 1)))
    ask(order("cid", entry("tea", 3)))
    ask(cancel(2))
    assert ask(NEEDED) == needed(buy("jam", 3), buy("tea", 4, 1, 3))


def test_nothing_needed_in_an_empty_shop(ask):
    assert ask(NEEDED) == needed()


def test_stock_of_all_places_and_minimum_count(ask):
    ask(receive("tea", "shelf", 2))
    ask(receive("tea", "cellar", 3))
    ask(minimum("tea", 4))
    ask(order("ann", entry("tea", 2), entry("TEA", 1)))
    assert ask(NEEDED) == needed(buy("tea", 2, 1))
    ask(receive("tea", "shelf", 2))
    assert ask(NEEDED) == needed()


def test_orders_are_listed_even_if_one_alone_could_be_shipped(ask):
    ask(receive("tea", "shelf", 5))
    ask(order("ann", entry("tea", 5)))
    assert ask(NEEDED) == needed()
    ask(order("bob", entry("tea", 1)))
    assert ask(NEEDED) == needed(buy("tea", 1, 1, 2))


def test_items_are_sorted_by_character_codes(ask):
    ask(order("ann", entry("ab", 1), entry("a1", 1), entry("a-b", 1)))
    names = [line["item"] for line in ask(NEEDED)["ok"]]
    assert names == ["a-b", "a1", "ab"]


def test_orders_are_ascending_as_numbers(ask):
    for _ in range(11):
        ask(order("ann", entry("tea", 1)))
    assert ask(NEEDED) == needed(buy("tea", 11, *range(1, 12)))


def test_shipped_orders_and_returns(ask):
    ask(receive("tea", "shelf", 3))
    ask(minimum("tea", 2))
    ask(order("ann", entry("tea", 3)))
    ask(ship(1))
    assert ask(NEEDED) == needed(buy("tea", 2))
    ask(return_(1, "tea", 1, "shelf"))
    assert ask(NEEDED) == needed(buy("tea", 1))


def test_minimum_of_zero_needs_nothing(ask):
    ask(minimum("tea", 2))
    ask(minimum("tea", 0))
    assert ask(NEEDED) == needed()


def test_kit_is_treated_like_any_item(ask):
    ask(recipe("box", entry("tea", 2)))
    ask(receive("tea", "shelf", 4))
    ask(order("ann", entry("box", 1)))
    assert ask(NEEDED) == needed(buy("box", 1, 1))
    ask(build("box", "shelf", 1))
    assert ask(NEEDED) == needed()


def test_needed_is_no_change(ask):
    ask(order("ann", entry("tea", 1)))
    assert ask(NEEDED) == needed(buy("tea", 1, 1))
    assert ask(UNDO) == undone("order")
    assert ask(NEEDED) == needed()
    assert ask(NEEDED) == needed()
    assert ask(REDO) == redone("order")
    assert ask(NEEDED) == needed(buy("tea", 1, 1))


def test_needed_names_no_low_items(ask):
    ask(receive("tea", "shelf", 1))
    ask(minimum("tea", 1))
    ask(take("tea", "shelf", 1))
    assert ask(NEEDED) == needed(buy("tea", 1))
