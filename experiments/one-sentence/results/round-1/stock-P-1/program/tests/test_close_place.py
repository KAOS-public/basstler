"""Giving up a place: the command close-place."""

import pytest
from test_limit import counted, full, limit
from test_listings import at_place, place
from test_main import bad_name, places, receive, run, stock
from test_redo import REDO, redone
from test_undo import NOTHING, UNDO, undone


def close(where, to):
    return {"do": "close-place", "place": where, "to": to}


def moved(*pairs):
    return {"ok": {"moved": [{"item": item, "count": count} for item, count in pairs]}}


SAME_PLACE = {"error": "same-place"}


def test_everything_is_moved_and_added_to_what_is_there():
    answers = run(
        receive("tea", "cellar", 5),
        receive("jam", "cellar", 2),
        receive("tea", "shelf", 1),
        close(" Cellar", "SHELF "),
        place("cellar"),
        place("shelf"),
        stock("tea"),
    )
    assert answers[3:] == [
        moved(("jam", 2), ("tea", 5)),
        at_place(),
        at_place(("jam", 2), ("tea", 6)),
        places(shelf=6),
    ]


def test_moved_is_sorted_by_character_codes():
    names = ["ab", "a1", "a-b", "b", "a"]
    setup = [receive(name, "cellar", 1) for name in names]
    answers = run(*setup, close("cellar", "shelf"))
    assert answers[-1] == moved(*[(name, 1) for name in ["a", "a-b", "a1", "ab", "b"]])


@pytest.mark.parametrize("setup", [[], [receive("tea", "cellar", 1)]])
def test_nothing_stored_at_a_place(setup):
    taken = [{"do": "take", "item": "tea", "place": "cellar", "count": 1}] * len(setup)
    answers = run(
        *setup,
        *taken,
        receive("jam", "shelf", 5),
        limit("shelf", 1),
        close("cellar", "shelf"),
    )
    assert answers[-1] == moved()


@pytest.mark.parametrize("setup", [[], [receive("tea", "cellar", 1)]])
def test_same_place(setup):
    answers = run(*setup, close("cellar", " Cellar "))
    assert answers[-1] == SAME_PLACE


@pytest.mark.parametrize(
    "call, field",
    [
        (close("?", "?"), "place"),
        (close("cellar", "?"), "to"),
        ({"do": "close-place", "to": "shelf"}, "place"),
        ({"do": "close-place", "place": "cellar"}, "to"),
    ],
)
def test_wrong_names(call, field):
    assert run(call, UNDO) == [bad_name(field), NOTHING]


def test_the_limit_of_the_closed_place_is_removed():
    answers = run(
        limit("cellar", 1),
        close("cellar", "shelf"),
        receive("tea", "cellar", 9),
    )
    assert answers[1:] == [moved(), counted(9)]


def test_a_closed_place_may_get_a_new_limit():
    answers = run(
        limit("cellar", 1),
        close("cellar", "shelf"),
        limit("cellar", 2),
        receive("tea", "cellar", 3),
    )
    assert answers[-1] == full(2)


def test_what_does_not_fit_changes_nothing():
    answers = run(
        receive("jam", "cellar", 2),
        receive("tea", "cellar", 5),
        limit("cellar", 7),
        limit("shelf", 6),
        close("cellar", "shelf"),
        place("cellar"),
        place("shelf"),
        receive("ale", "cellar", 1),
        UNDO,
    )
    assert answers[4:] == [
        full(6),
        at_place(("jam", 2), ("tea", 5)),
        at_place(),
        full(0),
        undone("limit"),
    ]


def test_the_target_may_be_filled_up_to_its_limit():
    answers = run(
        receive("jam", "cellar", 2),
        receive("tea", "cellar", 5),
        limit("shelf", 7),
        close("cellar", "shelf"),
        receive("ale", "shelf", 1),
    )
    assert answers[-2:] == [moved(("jam", 2), ("tea", 5)), full(0)]


def test_undo_and_redo():
    answers = run(
        receive("tea", "cellar", 5),
        limit("cellar", 5),
        close("cellar", "shelf"),
        UNDO,
        stock("tea"),
        receive("tea", "cellar", 1),
        REDO,
        stock("tea"),
        receive("tea", "cellar", 9),
    )
    assert answers[3:] == [
        undone("close-place"),
        places(cellar=5),
        full(0),
        redone("close-place"),
        places(shelf=5),
        counted(9),
    ]


def test_closing_an_empty_place_is_a_change():
    answers = run(close("cellar", "shelf"), UNDO, UNDO)
    assert answers[1:] == [undone("close-place"), NOTHING]
