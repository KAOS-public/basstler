"""Tests of giving up a place."""

import pytest

from test_limits import full, limit
from test_main import UNDO, receive, run, undone
from test_redo import REDO, redone


def close(place, to):
    return {"do": "close-place", "place": place, "to": to}


def moved(*lines):
    return {"ok": {"moved": [
        {"item": item, "count": count} for item, count in lines]}}


def contents(place):
    return {"do": "place", "place": place}


def holds(*lines):
    return {"ok": [{"item": item, "count": count} for item, count in lines]}


def test_everything_is_brought_over_and_listed_by_item_name():
    assert run(
        receive("tea", "cellar", 5),
        receive("jam", "cellar", 2),
        receive("tea", "shelf", 1),
        close(" Cellar", "SHELF"),
        contents("cellar"),
        contents("shelf"),
    )[3:] == [
        moved(("jam", 2), ("tea", 5)),
        holds(),
        holds(("jam", 2), ("tea", 6)),
    ]


def test_the_limit_of_the_closed_place_is_removed():
    assert run(
        limit("cellar", 1),
        close("cellar", "shelf"),
        receive("tea", "cellar", 9),
    )[1:] == [moved(), {"ok": {"count": 9}}]


def test_the_limit_of_the_target_stays():
    assert run(
        limit("shelf", 3),
        receive("tea", "cellar", 3),
        close("cellar", "shelf"),
        receive("tea", "shelf", 1),
    )[2:] == [moved(("tea", 3)), full(0)]


def test_too_much_for_the_target_changes_nothing():
    assert run(
        receive("jam", "cellar", 2),
        receive("tea", "cellar", 3),
        limit("cellar", 5),
        limit("shelf", 4),
        close("cellar", "shelf"),
        contents("cellar"),
        contents("shelf"),
        receive("tea", "cellar", 1),
    )[4:] == [full(4), holds(("jam", 2), ("tea", 3)), holds(), full(0)]


def test_an_empty_place_is_closed_even_if_the_target_is_over_its_limit():
    assert run(
        receive("tea", "shelf", 5),
        limit("shelf", 1),
        receive("tea", "cellar", 1),
        {"do": "take", "item": "tea", "place": "cellar", "count": 1},
        close("cellar", "shelf"),
    )[-1] == moved()


@pytest.mark.parametrize("request_, error", [
    (close("shelf", " Shelf"), {"error": "same-place"}),
    (close("1", "1"), {"error": "bad-name", "field": "place"}),
    (close("shelf", None), {"error": "bad-name", "field": "to"}),
])
def test_refusals(request_, error):
    assert run(request_) == [error]


def test_undo_and_redo_take_the_closing_as_one_change():
    questions = (contents("cellar"), contents("shelf"))
    answers = run(
        receive("jam", "cellar", 2),
        receive("tea", "cellar", 3),
        limit("cellar", 5),
        close("cellar", "shelf"),
        UNDO,
        *questions,
        receive("tea", "cellar", 1),
        REDO,
        *questions,
        receive("tea", "cellar", 9),
    )
    assert answers[4:] == [
        undone("close-place"),
        holds(("jam", 2), ("tea", 3)),
        holds(),
        full(0),
        redone("close-place"),
        holds(),
        holds(("jam", 2), ("tea", 3)),
        {"ok": {"count": 9}},
    ]


def test_closing_a_place_never_used_is_a_change():
    assert run(close("attic", "shelf"), UNDO) == [
        moved(), undone("close-place")]
