"""Gift boxes packed from other goods: the commands recipe and build."""

import pytest
from test_delivery import entry
from test_limit import counted, full, limit
from test_listings import ITEMS, at_place, in_all, place
from test_main import bad_count, bad_name, receive, run
from test_minimum import minimum
from test_redo import REDO, redone
from test_shipping import short
from test_undo import NOTHING, UNDO, undone


def recipe(kit, *parts):
    return {"do": "recipe", "kit": kit, "parts": list(parts)}


def build(kit, where, count):
    return {"do": "build", "kit": kit, "place": where, "count": count}


def noted(kit, parts):
    return {"ok": {"kit": kit, "parts": parts}}


NO_RECIPE = {"error": "no-recipe"}
OWN_PART = {"error": "own-part"}
BOX = recipe("box", entry("tea", 2), entry("jam", 1))
GOODS = [receive("tea", "shelf", 7), receive("jam", "shelf", 4)]


def test_the_examples():
    answers = run(BOX, *GOODS, build("box", "shelf", 3), place("shelf"))
    assert answers[0] == noted("box", 2)
    assert answers[3:] == [
        counted(3),
        at_place(("box", 3), ("jam", 1), ("tea", 1)),
    ]


def test_kits_add_to_those_already_there():
    answers = run(BOX, *GOODS, receive("box", "shelf", 2), build(" Box", "SHELF ", 1))
    assert answers[-1] == counted(3)


def test_entries_for_one_item_are_joined_at_the_first():
    split = recipe("box", entry("tea", 1), entry("jam", 9), entry(" TEA ", 2))
    answers = run(split, receive("tea", "shelf", 2), build("box", "shelf", 1))
    assert answers[0] == noted("box", 2)
    assert answers[2] == short("tea", 2)


def test_a_new_recipe_replaces_the_old_one():
    answers = run(
        BOX,
        recipe("box", entry("jam", 2)),
        *GOODS,
        build("box", "shelf", 2),
        place("shelf"),
    )
    assert answers[-1] == at_place(("box", 2), ("tea", 7))


@pytest.mark.parametrize("own", ["box", " BOX "])
def test_a_kit_is_no_part_of_itself(own):
    answers = run(
        recipe("box", entry("tea", 1), entry(own, 1)),
        build("box", "shelf", 1),
        UNDO,
    )
    assert answers == [OWN_PART, NO_RECIPE, NOTHING]


def test_a_refused_recipe_keeps_the_old_one():
    answers = run(BOX, recipe("box", entry("box", 1)), build("box", "shelf", 1))
    assert answers[1:] == [OWN_PART, short("tea", 0)]


@pytest.mark.parametrize(
    "wrong_call, error",
    [
        (recipe("?"), bad_name("kit")),
        (recipe("box"), {"error": "bad-list", "field": "parts"}),
        (
            recipe("box", entry("box", 1), entry("tea", 0)),
            {**bad_count(), "line": 2},
        ),
        (recipe("box", entry("?", 1)), {**bad_name("item"), "line": 1}),
        (build("?", "?", 0), bad_name("kit")),
        (build("box", "?", 0), bad_name("place")),
        (build("box", "shelf", 0), bad_count()),
    ],
)
def test_wrong_fields(wrong_call, error):
    assert run(wrong_call, UNDO) == [error, NOTHING]


def test_the_first_short_part_of_the_recipe_is_reported():
    answers = run(
        BOX,
        receive("tea", "shelf", 4),
        receive("tea", "cellar", 50),
        build("box", "shelf", 3),
        build("box", "shelf", 2),
        place("shelf"),
    )
    assert answers[3:] == [
        short("tea", 4),
        short("jam", 0),
        at_place(("tea", 4)),
    ]


def test_the_parts_leave_room_for_the_kits():
    answers = run(BOX, *GOODS, limit("shelf", 11), build("box", "shelf", 3))
    assert answers[-1] == counted(3)


def test_kits_that_do_not_fit_change_nothing():
    pair = recipe("pair", entry("tea", 1))
    answers = run(
        pair,
        receive("tea", "shelf", 5),
        limit("shelf", 2),
        build("pair", "shelf", 3),
        place("shelf"),
    )
    assert answers[-2:] == [full(0), at_place(("tea", 5))]


def test_parts_may_become_low():
    answers = run(
        BOX,
        *GOODS,
        minimum("tea", 3),
        minimum("jam", 2),
        minimum("box", 1),
        build("box", "shelf", 3),
    )
    assert answers[-1] == {**counted(3), "low": ["jam", "tea"]}


def test_undo_and_redo_of_a_build():
    answers = run(
        BOX,
        *GOODS,
        build("box", "shelf", 3),
        UNDO,
        ITEMS,
        REDO,
        ITEMS,
    )
    assert answers[4:] == [
        undone("build"),
        in_all(("jam", 4), ("tea", 7)),
        redone("build"),
        in_all(("box", 3), ("jam", 1), ("tea", 1)),
    ]


def test_undo_and_redo_of_a_recipe():
    short_of_jam = build("box", "shelf", 1)
    answers = run(
        BOX,
        recipe("box", entry("jam", 2)),
        UNDO,
        short_of_jam,
        UNDO,
        short_of_jam,
        REDO,
        short_of_jam,
    )
    assert answers[2:] == [
        undone("recipe"),
        short("tea", 0),
        undone("recipe"),
        NO_RECIPE,
        redone("recipe"),
        short("tea", 0),
    ]


def test_a_recipe_puts_nothing_in_stock():
    assert run(BOX, ITEMS)[1] == in_all()


def test_a_kit_in_stock_cannot_be_built_without_recipe():
    answers = run(receive("box", "shelf", 1), build("box", "shelf", 1))
    assert answers[1] == NO_RECIPE
