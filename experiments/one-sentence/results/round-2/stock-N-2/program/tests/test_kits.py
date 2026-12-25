"""Tests of kits, talking to the program as a user does."""

import pytest

from test_main import UNDO, ask_stock, receive, run, stock_answer, undone
from test_redo import REDO, limit, redone


def recipe(kit, *parts):
    return {"do": "recipe", "kit": kit,
            "parts": [{"item": item, "count": count} for item, count in parts]}


def build(kit, place, count):
    return {"do": "build", "kit": kit, "place": place, "count": count}


def made(kit, parts):
    return {"ok": {"kit": kit, "parts": parts}}


def count_is(count):
    return {"ok": {"count": count}}


def short_of(item, have):
    return {"error": "not-enough", "item": item, "have": have}


NO_RECIPE = {"error": "no-recipe"}
BOX = recipe("box", ("tea", 2), ("jam", 1))
STOCKED = (receive("tea", "shelf", 7), receive("jam", "shelf", 5), BOX)


def after_stocking(*requests):
    return run(*STOCKED, *requests)[len(STOCKED):]


def test_recipe_counts_different_items():
    answers = run(recipe(" Box", ("tea", 1), ("jam", 1), ("TEA ", 1)))
    assert answers == [made("box", 2)]


def test_build_turns_parts_into_kits_at_the_place():
    answers = after_stocking(
        build("BOX", "shelf", 2), build("box", "shelf", 1),
        ask_stock("tea"), ask_stock("jam"), ask_stock("box"))
    assert answers == [
        count_is(2), count_is(3), stock_answer(("shelf", 1)),
        stock_answer(("shelf", 2)), stock_answer(("shelf", 3))]


def test_joined_entries_are_needed_together():
    answers = run(
        receive("tea", "shelf", 2), recipe("box", ("tea", 1), ("tea", 2)),
        build("box", "shelf", 1))
    assert answers[-1] == short_of("tea", 2)


def test_first_short_part_of_the_recipe_is_named_and_nothing_changes():
    answers = run(
        receive("tea", "shelf", 4), receive("jam", "cellar", 9),
        recipe("box", ("tea", 1), ("jam", 1), ("nut", 1)),
        build("box", "shelf", 2), ask_stock("tea"))
    assert answers[-2:] == [short_of("jam", 0), stock_answer(("shelf", 4))]
    assert after_stocking(build("box", "shelf", 6))[0] == short_of("tea", 7)


def test_a_new_recipe_replaces_the_old_one():
    answers = after_stocking(
        recipe("box", ("jam", 2)), build("box", "shelf", 1),
        ask_stock("tea"), ask_stock("jam"))
    assert answers[-2:] == [
        stock_answer(("shelf", 7)), stock_answer(("shelf", 3))]


def test_build_without_a_recipe_is_refused():
    assert run(build("box", "shelf", 1)) == [NO_RECIPE]


def test_own_part_is_refused_with_its_line_and_keeps_the_old_recipe():
    answers = after_stocking(
        recipe("box", ("jam", 1), (" BOX", 1)), build("box", "shelf", 1),
        ask_stock("tea"))
    assert answers == [
        {"error": "own-part", "line": 2}, count_is(1),
        stock_answer(("shelf", 5))]


@pytest.mark.parametrize("request_, answer", [
    (recipe("!"), {"error": "bad-name", "field": "kit"}),
    (recipe("box"), {"error": "bad-list", "field": "parts"}),
    (recipe("box", ("box", 1), ("tea", 0)),
     {"error": "bad-count", "field": "count", "line": 2}),
    (build("!", "!", 0), {"error": "bad-name", "field": "kit"}),
    (build("box", "!", 0), {"error": "bad-name", "field": "place"}),
    (build("box", "shelf", 0), {"error": "bad-count", "field": "count"}),
])
def test_wrong_fields(request_, answer):
    assert run(request_) == [answer]


def test_the_parts_make_room_for_the_kits():
    answers = after_stocking(
        limit("shelf", 12), build("box", "shelf", 2))
    assert answers[-1] == count_is(2)


def test_a_full_place_refuses_and_takes_nothing():
    # One tea leaves 12 pieces, so 11 stay, over the limit of 9.
    answers = run(
        receive("tea", "shelf", 8), receive("jam", "shelf", 4),
        recipe("box", ("tea", 1)), limit("shelf", 9),
        build("box", "shelf", 1), ask_stock("tea"))
    assert answers[-2:] == [
        {"error": "place-full", "room": 0}, stock_answer(("shelf", 8))]


def test_too_few_parts_come_before_a_full_place():
    answers = after_stocking(limit("shelf", 1), build("box", "shelf", 6))
    assert answers[-1] == short_of("tea", 7)


def test_undo_and_redo_of_recipe_and_build():
    answers = after_stocking(
        build("box", "shelf", 2), UNDO, ask_stock("tea"), ask_stock("box"),
        UNDO, build("box", "shelf", 1), REDO, REDO, ask_stock("box"))
    assert answers[1:] == [
        undone("build"), stock_answer(("shelf", 7)), stock_answer(),
        undone("recipe"), NO_RECIPE, redone("recipe"), redone("build"),
        stock_answer(("shelf", 2))]


def test_build_warns_of_parts_it_makes_low():
    answers = after_stocking(
        {"do": "minimum", "item": "tea", "count": 6},
        build("box", "shelf", 1))
    assert answers[-1] == {**count_is(1), "low": ["tea"]}
