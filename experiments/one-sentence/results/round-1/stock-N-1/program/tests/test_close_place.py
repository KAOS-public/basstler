"""Tests giving up a place."""

import pytest

from test_limit import count_now, full, limit, limit_set
from test_program import receive, run, stock, stock_answer
from test_redo import REDO, redone
from test_undo import UNDO, undone


def close(place, to):
    return {"do": "close-place", "place": place, "to": to}


def moved(*pairs):
    return {"ok": {"moved": [
        {"item": item, "count": count} for item, count in pairs]}}


def place(name):
    return {"do": "place", "place": name}


def test_everything_is_moved_and_listed_by_name():
    answers = run(
        receive("tea", "cellar", 5),
        receive("jam", "cellar", 2),
        receive("tea", "shelf", 1),
        close(" Cellar ", "SHELF"),
        stock("tea"),
        stock("jam"),
        place("cellar"),
    )
    assert answers[3:] == [
        moved(("jam", 2), ("tea", 5)), stock_answer(("shelf", 6)),
        stock_answer(("shelf", 2)), {"ok": []},
    ]


def test_limit_of_the_closed_place_is_removed():
    answers = run(
        limit("cellar", 1), close("cellar", "shelf"),
        receive("tea", "cellar", 9))
    assert answers[1:] == [moved(), count_now(9)]


def test_closed_place_may_get_a_new_limit():
    answers = run(
        receive("tea", "cellar", 1), close("cellar", "shelf"),
        limit("cellar", 2), receive("tea", "cellar", 3))
    assert answers[2:] == [limit_set("cellar", 2), full(2)]


def test_pieces_may_fill_the_target_to_its_limit():
    answers = run(
        limit("shelf", 7),
        receive("jam", "cellar", 2),
        receive("tea", "cellar", 5),
        close("cellar", "shelf"),
        receive("tea", "shelf", 1),
    )
    assert answers[3:] == [moved(("jam", 2), ("tea", 5)), full(0)]


def test_pieces_not_all_fitting_change_nothing():
    answers = run(
        limit("cellar", 7),
        limit("shelf", 7),
        receive("jam", "cellar", 2),
        receive("tea", "cellar", 5),
        receive("salt", "shelf", 1),
        close("cellar", "shelf"),
        place("cellar"),
        receive("tea", "cellar", 1),
        UNDO,
    )
    assert answers[5:] == [
        full(6),
        {"ok": [{"item": "jam", "count": 2}, {"item": "tea", "count": 5}]},
        full(0),
        undone("receive"),
    ]


@pytest.mark.parametrize("setup", [[], [receive("tea", "cellar", 1),
                                        UNDO]])
def test_empty_place_succeeds_although_target_is_over_its_limit(setup):
    answers = run(
        receive("tea", "shelf", 5), limit("shelf", 1), *setup,
        close("cellar", "shelf"))
    assert answers[-1] == moved()


@pytest.mark.parametrize("setup", [[], [receive("tea", "shelf", 5),
                                        limit("shelf", 1)]])
def test_same_place(setup):
    answers = run(*setup, close("shelf", " Shelf"))
    assert answers[-1] == {"error": "same-place"}


@pytest.mark.parametrize("request_, field", [
    (close("?", "?"), "place"),
    (close("shelf", None), "to"),
    ({"do": "close-place", "to": "shelf"}, "place"),
])
def test_bad_names(request_, field):
    assert run(request_) == [{"error": "bad-name", "field": field}]


def test_undo_and_redo_bring_pieces_and_limit_back_and_forth():
    answers = run(
        limit("cellar", 5),
        receive("tea", "cellar", 5),
        close("cellar", "shelf"),
        UNDO,
        stock("tea"),
        receive("jam", "attic", 1),
        UNDO,
        receive("tea", "cellar", 1),
        close("cellar", "shelf"),
        UNDO,
        REDO,
        stock("tea"),
        receive("tea", "cellar", 6),
    )
    assert answers[3:5] == [undone("close-place"), stock_answer(("cellar", 5))]
    assert answers[7] == full(0)
    assert answers[-3:] == [
        redone("close-place"), stock_answer(("shelf", 5)), count_now(6)]


def test_closing_an_empty_place_is_a_change():
    answers = run(close("cellar", "shelf"), UNDO)
    assert answers[-1] == undone("close-place")
