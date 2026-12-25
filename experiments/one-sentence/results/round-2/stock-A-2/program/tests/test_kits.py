"""Kits: their recipes and the building of them."""
import pytest

UNDO = {"do": "undo"}
REDO = {"do": "redo"}


def entry(item, count):
    return {"item": item, "count": count}


def recipe(kit, *parts):
    return {"do": "recipe", "kit": kit, "parts": list(parts)}


def build(count, kit="box", place="shelf"):
    return {"do": "build", "kit": kit, "place": place, "count": count}


def receive(item, count, place="shelf"):
    return {"do": "receive", "item": item, "place": place, "count": count}


def held(ask, place="shelf"):
    lines = ask({"do": "place", "place": place})["ok"]
    return {line["item"]: line["count"] for line in lines}


BOX = recipe("box", entry("tea", 2), entry("jam", 1))


def stocked(ask, tea=10, jam=10):
    ask(BOX)
    ask(receive("tea", tea))
    ask(receive("jam", jam))


def test_recipe_counts_different_items(ask):
    assert ask(BOX) == {"ok": {"kit": "box", "parts": 2}}
    joined = recipe(" Box ", entry("tea", 1), entry("TEA", 2))
    assert ask(joined) == {"ok": {"kit": "box", "parts": 1}}


def test_build_takes_parts_and_puts_kits(ask):
    stocked(ask)
    assert ask(build(3)) == {"ok": {"count": 3}}
    assert ask(build(1)) == {"ok": {"count": 4}}
    assert held(ask) == {"box": 4, "tea": 2, "jam": 6}


def test_joined_part_keeps_first_position(ask):
    ask(recipe("box", entry("tea", 1), entry("jam", 1), entry("tea", 2)))
    assert ask(build(1)) == {"error": "not-enough", "item": "tea", "have": 0}
    ask(receive("tea", 2))
    ask(receive("jam", 1))
    assert ask(build(1)) == {"error": "not-enough", "item": "tea", "have": 2}


def test_new_recipe_replaces_the_old(ask):
    stocked(ask)
    ask(recipe("box", entry("jam", 4)))
    ask(build(1))
    assert held(ask) == {"box": 1, "tea": 10, "jam": 6}


def test_own_part_keeps_the_old_recipe(ask):
    stocked(ask)
    bad = recipe("box", entry("jam", 1), entry("Box", 1))
    assert ask(bad) == {"error": "own-part"}
    ask(build(1))
    assert held(ask) == {"box": 1, "tea": 8, "jam": 9}


@pytest.mark.parametrize("request_object, error", [
    (recipe("?"), {"error": "bad-name", "field": "kit"}),
    (recipe("box"), {"error": "bad-list", "field": "parts"}),
    (recipe("box", entry("box", 1), entry("tea", 0)),
     {"error": "bad-count", "field": "count", "line": 2}),
    (build(0, kit="?"), {"error": "bad-name", "field": "kit"}),
    (build(0, place="?"), {"error": "bad-name", "field": "place"}),
    (build(0), {"error": "bad-count", "field": "count"}),
    (build(1), {"error": "no-recipe"}),
])
def test_refused_calls(ask, request_object, error):
    assert ask(request_object) == error


def test_missing_part_changes_nothing(ask):
    stocked(ask, tea=10, jam=2)
    ask(receive("jam", 9, place="cellar"))
    assert ask(build(3)) == {"error": "not-enough", "item": "jam", "have": 2}
    assert held(ask) == {"tea": 10, "jam": 2}


def test_limit_counts_after_parts_are_taken(ask):
    stocked(ask, tea=4, jam=2)
    ask({"do": "limit", "place": "shelf", "count": 6})
    assert ask(build(2)) == {"ok": {"count": 2}}


def test_full_place_changes_nothing(ask):
    stocked(ask, tea=2, jam=1)
    ask(receive("salt", 5))
    ask({"do": "limit", "place": "shelf", "count": 5})
    assert ask(build(1)) == {"error": "place-full", "room": 0}
    assert held(ask) == {"tea": 2, "jam": 1, "salt": 5}


def test_build_warns_of_low_parts(ask):
    stocked(ask)
    ask({"do": "minimum", "item": "tea", "count": 9})
    assert ask(build(1)) == {"ok": {"count": 1}, "low": ["tea"]}


def test_undo_and_redo(ask):
    stocked(ask)
    ask(recipe("box", entry("jam", 4)))
    ask(build(1))
    assert ask(UNDO) == {"ok": {"undone": "build"}}
    assert held(ask) == {"tea": 10, "jam": 10}
    assert ask(UNDO) == {"ok": {"undone": "recipe"}}
    ask(build(1))
    assert held(ask) == {"box": 1, "tea": 8, "jam": 9}
    ask(UNDO)
    ask(UNDO)  # the second jam delivery
    ask(UNDO)  # the tea
    ask(UNDO)  # the first recipe
    assert ask(build(1)) == {"error": "no-recipe"}
    for command in ["recipe", "receive", "receive"]:
        assert ask(REDO) == {"ok": {"redone": command}}
    ask(build(1))
    assert held(ask) == {"box": 1, "tea": 8, "jam": 9}
