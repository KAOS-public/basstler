"""Tests of redo, through the program as a user talks to it."""

from test_main import (
    NOTHING_TO_UNDO, UNDO, ask_stock, receive, run, stock_answer, undone)
from test_orders import order, show

REDO = {"do": "redo"}
NOTHING_TO_REDO = {"error": "nothing-to-redo"}


def redone(command):
    return {"ok": {"redone": command}}


def take(item, place, count):
    return {"do": "take", "item": item, "place": place, "count": count}


def limit(place, count):
    return {"do": "limit", "place": place, "count": count}


def test_redo_with_nothing_taken_back_is_refused():
    assert run(REDO, receive("tea", "shelf", 1), REDO)[::2] == [
        NOTHING_TO_REDO, NOTHING_TO_REDO]


def test_redo_brings_changes_back_in_turn_and_undo_takes_them_again():
    answers = run(
        receive("tea", "shelf", 5), take("tea", "shelf", 2), UNDO, UNDO,
        REDO, ask_stock("tea"), REDO, ask_stock("tea"), REDO,
        UNDO, UNDO, UNDO)
    assert answers[4:] == [
        redone("receive"), stock_answer(("shelf", 5)),
        redone("take"), stock_answer(("shelf", 3)), NOTHING_TO_REDO,
        undone("take"), undone("receive"), NOTHING_TO_UNDO]


def test_redo_restores_orders_stock_and_returns():
    questions = (show(1), ask_stock("tea"), {"do": "items"})
    changes = (
        {"do": "price", "item": "tea", "price": 3},
        receive("tea", "shelf", 4),
        order("ann", ("tea", 3)),
        {"do": "ship", "order": 1},
        {"do": "return", "order": 1, "item": "tea", "count": 2,
         "place": "cellar"},
    )
    count = len(changes)
    answers = run(
        *changes, *questions, *[UNDO] * count, *[REDO] * count, *questions,
        {"do": "return", "order": 1, "item": "tea", "count": 2,
         "place": "cellar"})
    before = answers[count:count + 3]
    assert answers[-4:-1] == before
    assert answers[-1] == {"error": "too-many", "left": 1}


def test_a_new_change_ends_redo_even_if_it_changes_no_value():
    answers = run(
        limit("shelf", 9), receive("tea", "shelf", 1), UNDO,
        limit("shelf", 9), REDO)
    assert answers[-1] == NOTHING_TO_REDO


def test_questions_and_refused_calls_keep_what_can_be_brought_back():
    answers = run(
        receive("tea", "shelf", 1), UNDO, ask_stock("tea"),
        take("tea", "shelf", 1),
        {"do": "delivery", "place": "shelf", "lines": [
            {"item": "tea", "count": 1}, {"item": "jam", "count": 0}]},
        UNDO, REDO, ask_stock("tea"))
    assert answers[-2:] == [redone("receive"), stock_answer(("shelf", 1))]


def test_redo_is_not_stopped_by_a_limit():
    # The take leaves the place over its limit, both times.
    answers = run(
        receive("tea", "shelf", 5), limit("shelf", 2), take("tea", "shelf", 1),
        UNDO, REDO, ask_stock("tea"))
    assert answers[-2:] == [redone("take"), stock_answer(("shelf", 4))]


def test_redo_may_fill_a_place_over_its_limit():
    # The limit is set first, then undone and redone around a full place.
    answers = run(
        receive("tea", "shelf", 5), limit("shelf", 1), UNDO, REDO,
        ask_stock("tea"), receive("tea", "shelf", 1))
    assert answers[-3:] == [
        redone("limit"), stock_answer(("shelf", 5)),
        {"error": "place-full", "room": 0}]


def test_redo_warns_of_items_it_makes_low():
    answers = run(
        receive("tea", "shelf", 5),
        {"do": "minimum", "item": "tea", "count": 3},
        take("tea", "shelf", 4), UNDO, REDO)
    assert answers[-1] == {**redone("take"), "low": ["tea"]}
