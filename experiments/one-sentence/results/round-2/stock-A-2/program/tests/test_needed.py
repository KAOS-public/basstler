"""The shopping list: what must be bought."""

NEEDED = {"do": "needed"}
UNDO = {"do": "undo"}
REDO = {"do": "redo"}


def entry(item, count):
    return {"item": item, "count": count}


def order(*lines):
    return {"do": "order", "customer": "ann", "lines": list(lines)}


def receive(item, count, place="shelf"):
    return {"do": "receive", "item": item, "place": place, "count": count}


def minimum(item, count):
    return {"do": "minimum", "item": item, "count": count}


def short(item, buy, *orders):
    return {"item": item, "buy": buy, "orders": list(orders)}


def needed(ask):
    return ask(NEEDED)["ok"]


def test_nothing_needed(ask):
    assert ask(NEEDED) == {"ok": []}
    ask(receive("tea", 2))
    ask(order(entry("tea", 2)))
    assert ask(NEEDED) == {"ok": []}


def test_orders_and_minimums_minus_all_places(ask):
    ask(receive("tea", 1))
    ask(receive("tea", 2, place="cellar"))
    ask(order(entry("tea", 2)))
    ask(order(entry("jam", 1)))
    ask(order(entry("tea", 1), entry("tea", 1)))
    ask(minimum("tea", 3))
    ask(minimum("oil", 2))
    assert needed(ask) == [short("jam", 1, 2), short("oil", 2),
                           short("tea", 4, 1, 3)]


def test_sorted_by_character_codes(ask):
    for item in ("ab", "a1", "a-b", "B"):
        ask(minimum(item, 1))
    assert [line["item"] for line in needed(ask)] == ["a-b", "a1", "ab", "b"]


def test_only_open_orders_count(ask):
    ask(receive("tea", 1))
    ask(order(entry("tea", 1)))
    ask(order(entry("tea", 2)))
    ask(order(entry("tea", 3)))
    ask({"do": "ship", "order": 1})
    ask({"do": "cancel", "order": 2})
    assert needed(ask) == [short("tea", 3, 3)]
    ask({"do": "return", "order": 1, "item": "tea", "count": 1,
         "place": "shelf"})
    assert needed(ask) == [short("tea", 2, 3)]


def test_parts_of_a_kit_are_not_listed_because_of_it(ask):
    ask({"do": "recipe", "kit": "box", "parts": [entry("tea", 2)]})
    ask(order(entry("box", 1)))
    assert needed(ask) == [short("box", 1, 1)]
    ask(receive("tea", 2))
    assert needed(ask) == [short("box", 1, 1)]


def test_follows_undo_and_redo_without_being_a_change(ask):
    ask(order(entry("tea", 1)))
    assert needed(ask) == [short("tea", 1, 1)]
    assert ask(UNDO) == {"ok": {"undone": "order"}}
    assert needed(ask) == []
    assert ask(REDO) == {"ok": {"redone": "order"}}
    assert needed(ask) == [short("tea", 1, 1)]
