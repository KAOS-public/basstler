import pytest

from test_limits import full, limit
from test_low_stock import counted, low, minimum
from test_main import NOTHING_TO_UNDO, UNDO, bad_name, entry, listing
from test_main import receive, stock, undone
from test_redo import NOTHING_TO_REDO, REDO, redone


def recipe(kit, *parts):
    return {"do": "recipe", "kit": kit, "parts": list(parts)}


def known(kit, parts):
    return {"ok": {"kit": kit, "parts": parts}}


def build(kit, place, count):
    return {"do": "build", "kit": kit, "place": place, "count": count}


def short(item, have):
    return {"error": "not-enough", "item": item, "have": have}


NO_RECIPE = {"error": "no-recipe"}


def test_example_of_the_requirement(ask):
    assert ask(recipe("box", entry("tea", 2), entry("jam", 1))) == known("box", 2)
    ask(receive("tea", "shelf", 7))
    ask(receive("jam", "shelf", 3))
    assert ask(build("box", "shelf", 3)) == counted(3)
    assert ask(stock("tea")) == listing(("shelf", 1))
    assert ask(stock("jam")) == listing()
    assert ask(stock("box")) == listing(("shelf", 3))


def test_entries_of_one_item_are_joined_at_the_first(ask):
    parts = entry("tea", 2), entry("jam", 1), entry(" TEA ", 3)
    assert ask(recipe(" Box ", *parts)) == known("box", 2)
    ask(receive("tea", "shelf", 4))
    assert ask(build("BOX", " Shelf", 1)) == short("tea", 4)


def test_first_short_part_of_the_recipe_is_named(ask):
    ask(recipe("box", entry("tea", 2), entry("jam", 1)))
    assert ask(build("box", "shelf", 1)) == short("tea", 0)
    ask(receive("tea", "shelf", 2))
    ask(receive("jam", "cellar", 5))
    assert ask(build("box", "shelf", 1)) == short("jam", 0)
    assert ask(stock("tea")) == listing(("shelf", 2))


def test_new_recipe_replaces_the_old_one(ask):
    ask(recipe("box", entry("tea", 1)))
    ask(recipe("box", entry("jam", 1)))
    ask(receive("jam", "shelf", 1))
    assert ask(build("box", "shelf", 1)) == counted(1)


def test_kit_can_be_part_of_another_kit_and_counts_add_up(ask):
    ask(recipe("box", entry("tea", 1)))
    ask(recipe("crate", entry("box", 2)))
    ask(receive("tea", "shelf", 3))
    ask(build("box", "shelf", 2))
    assert ask(build("box", "shelf", 1)) == counted(3)
    assert ask(build("crate", "shelf", 1)) == counted(1)


def test_own_part_is_refused_and_keeps_the_old_recipe(ask):
    ask(recipe("box", entry("tea", 1)))
    reply = ask(recipe("box", entry("jam", 1), entry("BOX", 1)))
    assert reply == {"error": "own-part"}
    assert ask(build("box", "shelf", 1)) == short("tea", 0)
    assert ask(UNDO) == undone("recipe")
    assert ask(UNDO) == NOTHING_TO_UNDO


WRONG_CALLS = [
    (recipe("?"), bad_name("kit")),
    (recipe("box"), {"error": "bad-list", "field": "parts"}),
    (
        recipe("box", entry("box", 1), entry("?", 1)),
        {**bad_name("item"), "line": 2},
    ),
    (
        recipe("box", entry("tea", 0)),
        {"error": "bad-count", "field": "count", "line": 1},
    ),
    (build("?", "?", 0), bad_name("kit")),
    (build("box", "?", 0), bad_name("place")),
    (build("box", "shelf", 0), {"error": "bad-count", "field": "count"}),
    (build("box", "shelf", 1), NO_RECIPE),
]


@pytest.mark.parametrize("call, error", WRONG_CALLS)
def test_errors(ask, call, error):
    assert ask(call) == error
    assert ask(UNDO) == NOTHING_TO_UNDO


def test_parts_make_room_for_the_kits(ask):
    ask(recipe("box", entry("tea", 2)))
    ask(receive("tea", "shelf", 4))
    ask(limit("shelf", 4))
    assert ask(build("box", "shelf", 2)) == counted(2)


def test_kits_that_do_not_fit_leave_the_parts(ask):
    ask(recipe("box", entry("tea", 1)))
    ask(receive("tea", "shelf", 5))
    ask(limit("shelf", 2))
    assert ask(build("box", "shelf", 2)) == full(0)
    assert ask(stock("tea")) == listing(("shelf", 5))
    assert ask(UNDO) == undone("limit")


def test_build_names_parts_that_become_low(ask):
    ask(recipe("box", entry("tea", 1)))
    ask(receive("tea", "shelf", 1))
    ask(minimum("tea", 1))
    assert ask(build("box", "shelf", 1)) == low(counted(1), "tea")


def test_undo_and_redo_of_recipe_and_build(ask):
    ask(receive("tea", "shelf", 2))
    ask(recipe("box", entry("tea", 1)))
    ask(build("box", "shelf", 2))
    assert ask(UNDO) == undone("build")
    assert ask(stock("tea")) == listing(("shelf", 2))
    assert ask(stock("box")) == listing()
    assert ask(UNDO) == undone("recipe")
    assert ask(build("box", "shelf", 1)) == NO_RECIPE
    assert ask(REDO) == redone("recipe")
    assert ask(REDO) == redone("build")
    assert ask(stock("box")) == listing(("shelf", 2))
    assert ask(REDO) == NOTHING_TO_REDO
