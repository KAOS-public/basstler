import pytest

from test_main import (
    UNDO,
    bad_name,
    entry,
    move,
    order,
    receive,
    stock,
    take,
    undone,
)
from test_shipping import cancel, ship


def minimum(item, count):
    return {"do": "minimum", "item": item, "count": count}


def is_set(item, count):
    return {"ok": {"item": item, "minimum": count}}


def delivery(place, *lines):
    return {"do": "delivery", "place": place, "lines": list(lines)}


def low(reply, *items):
    return {**reply, "low": list(items)}


def counted(count):
    return {"ok": {"count": count}}


def test_example_of_the_requirement(ask):
    ask(receive("tea", "shelf", 7))
    assert ask(minimum("tea", 5)) == is_set("tea", 5)
    assert ask(take("tea", "shelf", 3)) == low(counted(4), "tea")


def test_item_is_low_only_below_its_minimum(ask):
    ask(receive("tea", "shelf", 5))
    assert ask(minimum(" TEA ", 5)) == is_set("tea", 5)
    assert ask(take("tea", "shelf", 1)) == low(counted(4), "tea")


def test_item_already_low_is_not_named_again(ask):
    assert ask(minimum("tea", 5)) == low(is_set("tea", 5), "tea")
    assert ask(minimum("tea", 9)) == is_set("tea", 9)
    assert ask(receive("tea", "shelf", 2)) == counted(2)
    assert ask(take("tea", "shelf", 1)) == counted(1)
    assert ask(stock("tea"))["ok"]["total"] == 1
    assert "low" not in ask(stock("tea"))


def test_item_that_recovered_is_named_again(ask):
    ask(minimum("tea", 1))
    assert ask(receive("tea", "shelf", 1)) == counted(1)
    assert ask(take("tea", "shelf", 1)) == low(counted(0), "tea")


def test_all_places_count_together(ask):
    ask(receive("tea", "shelf", 3))
    ask(receive("tea", "cellar", 3))
    assert ask(minimum("tea", 6)) == is_set("tea", 6)
    assert ask(move("tea", "shelf", "cellar", 3)) == {"ok": {"from": 0, "to": 6}}
    assert ask(take("tea", "cellar", 1)) == low(counted(5), "tea")


def test_minimum_of_zero_removes_the_minimum(ask):
    ask(receive("tea", "shelf", 1))
    ask(minimum("tea", 1))
    assert ask(minimum("tea", 0)) == is_set("tea", 0)
    assert ask(take("tea", "shelf", 1)) == counted(0)


def test_order_names_low_items_sorted_and_cancel_and_ship_name_none(ask):
    for item in ["tea", "a1", "a-b"]:
        ask(receive(item, "shelf", 2))
        ask(minimum(item, 1))
    lines = [entry("tea", 1), entry("a1", 1), entry("a-b", 1)]
    assert ask(order("ann", *lines)) == {"ok": {"order": 1}}
    assert ask(order("bob", *lines)) == low({"ok": {"order": 2}}, "a-b", "a1", "tea")
    assert ask(cancel(2)) == {"ok": {"order": 2}}
    assert "low" not in ask(ship(1))


def test_delivery_names_nothing_when_items_recover(ask):
    ask(minimum("tea", 2))
    reply = ask(delivery("shelf", entry("tea", 2)))
    assert reply == {"ok": {"pieces": 2}}


def test_undo_of_receive_and_delivery_names_low_items(ask):
    ask(minimum("tea", 1))
    ask(minimum("jam", 1))
    ask(delivery("shelf", entry("tea", 1), entry("jam", 1)))
    assert ask(UNDO) == low(undone("delivery"), "jam", "tea")
    ask(receive("tea", "shelf", 1))
    assert ask(UNDO) == low(undone("receive"), "tea")


def test_undo_takes_back_minimum(ask):
    ask(minimum("tea", 2))
    assert ask(UNDO) == undone("minimum")
    assert ask(receive("tea", "shelf", 1)) == counted(1)


def test_undo_of_removal_names_the_item(ask):
    ask(minimum("tea", 5))
    ask(minimum("tea", 0))
    assert ask(UNDO) == low(undone("minimum"), "tea")


@pytest.mark.parametrize("count", [0, 1_000_000])
def test_bounds_of_minimum_are_accepted(ask, count):
    assert ask(minimum("tea", count))["ok"] == {"item": "tea", "minimum": count}


@pytest.mark.parametrize("wrong", [-1, 1_000_001, 1.0, True, "1", None])
def test_wrong_minimum_is_refused_and_changes_nothing(ask, wrong):
    error = {"error": "bad-count", "field": "count"}
    assert ask(minimum("tea", wrong)) == error
    assert ask(UNDO) == {"error": "nothing-to-undo"}


def test_item_is_checked_before_count(ask):
    assert ask(minimum("1", -1)) == bad_name("item")


def test_example_of_ordered_pieces(ask):
    ask(receive("tea", "shelf", 10))
    ask(minimum("tea", 5))
    reply = ask(order("ann", entry("tea", 6)))
    assert reply == low({"ok": {"order": 1}}, "tea")
    assert "low" not in ask(ship(1))


def test_lines_and_open_orders_add_up(ask):
    ask(receive("tea", "shelf", 10))
    ask(minimum("tea", 5))
    assert "low" not in ask(order("ann", entry("tea", 2), entry("TEA", 3)))
    assert ask(order("bob", entry("tea", 1)))["low"] == ["tea"]


@pytest.mark.parametrize("close, left", [(cancel, 10), (ship, 4)])
def test_closed_orders_do_not_count(ask, close, left):
    ask(receive("tea", "shelf", 10))
    ask(order("ann", entry("tea", 6)))
    ask(close(1))
    assert ask(minimum("tea", left)) == is_set("tea", left)


def test_minimum_counts_orders_made_before_it(ask):
    ask(order("ann", entry("tea", 3)))
    ask(receive("tea", "shelf", 7))
    assert ask(minimum("tea", 5)) == low(is_set("tea", 5), "tea")


def test_item_without_minimum_is_not_low_when_overordered(ask):
    assert ask(order("ann", entry("tea", 3))) == {"ok": {"order": 1}}
    assert ask(minimum("tea", 0)) == is_set("tea", 0)
