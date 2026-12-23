"""Tests recipes and building kits."""

import pytest

from test_delivery import UNDO, entry
from test_program import receive, run, stock, stock_answer
from test_redo import REDO, limit, minimum, redone
from test_undo import undone


def recipe(kit, *parts):
    return {"do": "recipe", "kit": kit, "parts": list(parts)}


def build(kit, place, count):
    return {"do": "build", "kit": kit, "place": place, "count": count}


def made(kit, parts):
    return {"ok": {"kit": kit, "parts": parts}}


def built(count):
    return {"ok": {"count": count}}


def not_enough(item, have):
    return {"error": "not-enough", "item": item, "have": have}


NO_RECIPE = {"error": "no-recipe"}
BOX = recipe("box", entry("tea", 2), entry("jam", 1))


def test_recipe_counts_different_items():
    answers = run(BOX, recipe(
        " Box", entry("tea", 1), entry("jam", 1), entry("TEA", 1)))
    assert answers == [made("box", 2), made("box", 2)]


def test_build_takes_parts_from_the_place_and_puts_kits_there():
    answers = run(
        receive("tea", "shelf", 7), receive("jam", "shelf", 3),
        receive("tea", "attic", 5), BOX,
        build("box", "shelf", 2), build("Box ", " SHELF", 1),
        stock("tea"), stock("jam"), stock("box"),
    )
    assert answers[4:] == [
        built(2), built(3),
        stock_answer(("attic", 5), ("shelf", 1)),
        stock_answer(),
        stock_answer(("shelf", 3)),
    ]


def test_joined_entries_are_needed_together():
    answers = run(
        receive("tea", "shelf", 4),
        recipe("box", entry("tea", 2), entry("tea", 3)),
        build("box", "shelf", 1),
    )
    assert answers[-1] == not_enough("tea", 4)


def test_first_missing_part_of_the_recipe_is_reported():
    answers = run(
        recipe("box", entry("tea", 2), entry("jam", 1), entry("tea", 1)),
        build("box", "shelf", 1),
        receive("tea", "shelf", 3), build("box", "shelf", 1),
        stock("tea"),
    )
    assert answers[1] == not_enough("tea", 0)
    assert answers[3:] == [
        not_enough("jam", 0), stock_answer(("shelf", 3))]


def test_a_new_recipe_replaces_the_old_one():
    answers = run(
        BOX, recipe("box", entry("salt", 1)), receive("salt", "shelf", 1),
        build("box", "shelf", 1),
    )
    assert answers[-1] == built(1)


def test_build_without_recipe():
    assert run(build("box", "shelf", 1)) == [NO_RECIPE]


@pytest.mark.parametrize("request_, problem", [
    (recipe("box", entry("tea", 1), entry(" BOX", 1)),
     {"error": "own-part", "line": 2}),
    (recipe("box", entry("box", 1), entry("tea", 0)),
     {"error": "bad-count", "field": "count", "line": 2}),
    (recipe("?", entry("tea", 1)), {"error": "bad-name", "field": "kit"}),
    (recipe("box"), {"error": "bad-list", "field": "parts"}),
])
def test_refused_recipe_keeps_the_old_one(request_, problem):
    answers = run(
        recipe("box", entry("salt", 1)), request_,
        receive("salt", "shelf", 1), build("box", "shelf", 1),
    )
    assert answers[1] == problem
    assert answers[-1] == built(1)


@pytest.mark.parametrize("request_, field, error", [
    (build("?", "?", 0), "kit", "bad-name"),
    (build("box", "?", 0), "place", "bad-name"),
    (build("box", "shelf", 0), "count", "bad-count"),
])
def test_wrong_fields_of_build(request_, field, error):
    assert run(request_) == [{"error": error, "field": field}]


def test_parts_make_room_for_kits():
    answers = run(
        receive("tea", "shelf", 2), receive("jam", "shelf", 1),
        limit("shelf", 1), BOX, build("box", "shelf", 1),
    )
    assert answers[-1] == built(1)


def test_full_place_refuses_and_changes_nothing():
    answers = run(
        receive("tea", "shelf", 4),
        recipe("pair", entry("tea", 1)),
        limit("shelf", 2),
        build("pair", "shelf", 1),
        stock("tea"), stock("pair"),
    )
    # 3 tea are left when the kit is to be put in.
    assert answers[3:] == [
        {"error": "place-full", "room": 0},
        stock_answer(("shelf", 4)), stock_answer(),
    ]


def test_build_warns_of_low_parts_and_can_be_undone():
    answers = run(
        receive("tea", "shelf", 2), receive("jam", "shelf", 1),
        minimum("tea", 1), BOX, build("box", "shelf", 1),
        UNDO, stock("tea"), REDO,
    )
    assert answers[4:] == [
        {**built(1), "low": ["tea"]},
        undone("build"),
        stock_answer(("shelf", 2)),
        {**redone("build"), "low": ["tea"]},
    ]


def test_undo_of_recipe_brings_back_the_old_one():
    answers = run(
        BOX, recipe("box", entry("salt", 1)), UNDO,
        build("box", "shelf", 1), UNDO, build("box", "shelf", 1),
    )
    assert answers[2:] == [
        undone("recipe"), not_enough("tea", 0),
        undone("recipe"), NO_RECIPE,
    ]
