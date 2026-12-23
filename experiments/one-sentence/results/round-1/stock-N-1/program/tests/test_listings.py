"""Tests the lists of what is where through the running program."""

import pytest

from test_program import move, receive, run, stock, take


def place(name):
    return {"do": "place", "place": name}


ITEMS = {"do": "items"}


def place_answer(*items):
    return {"ok": [{"item": item, "count": count} for item, count in items]}


def items_answer(*items):
    return {"ok": [{"item": item, "total": total} for item, total in items]}


def test_lists_count_at_place_and_total_over_all_places():
    answers = run(
        receive("tea", "shelf", 2),
        receive("coffee", "shelf", 4),
        receive("tea", "cellar", 1),
        place("shelf"),
        ITEMS,
    )
    assert answers[-2:] == [
        place_answer(("coffee", 4), ("tea", 2)),
        items_answer(("coffee", 4), ("tea", 3)),
    ]


def test_lists_are_sorted_by_character_codes():
    names = ["tea", "a2", "coffee", "a-z"]
    answers = run(
        *(receive(name, "shelf", 1) for name in names), place("shelf"), ITEMS)
    expected = [(name, 1) for name in ("a-z", "a2", "coffee", "tea")]
    assert answers[-2:] == [place_answer(*expected), items_answer(*expected)]


@pytest.mark.parametrize("request_", [place("shelf"), ITEMS])
def test_lists_are_empty_at_the_start(request_):
    assert run(request_) == [{"ok": []}]


def test_place_never_used_is_empty():
    answers = run(receive("tea", "shelf", 1), place("attic"))
    assert answers[-1] == place_answer()


def test_items_without_pieces_are_not_listed():
    answers = run(
        receive("tea", "shelf", 1),
        take("tea", "shelf", 1),
        place("shelf"),
        ITEMS,
    )
    assert answers[-2:] == [place_answer(), items_answer()]


def test_lists_follow_a_move():
    answers = run(
        receive("tea", "shelf", 3),
        move("tea", "shelf", "cellar", 3),
        place("shelf"),
        place("cellar"),
        ITEMS,
    )
    assert answers[-3:] == [
        place_answer(), place_answer(("tea", 3)), items_answer(("tea", 3))]


def test_place_name_is_read_like_every_name():
    answers = run(receive("Tea", "shelf", 1), place(" SHELF "))
    assert answers[-1] == place_answer(("tea", 1))


@pytest.mark.parametrize("request_", [
    place("?"), place(None), place(5), {"do": "place"},
])
def test_wrong_or_missing_place_is_refused(request_):
    assert run(request_) == [{"error": "bad-name", "field": "place"}]


def test_items_ignores_fields_and_listing_changes_nothing():
    answers = run(
        receive("tea", "shelf", 1),
        {**ITEMS, "place": "?", "count": 0},
        place("attic"),
        stock("tea"),
    )
    assert answers[1] == items_answer(("tea", 1))
    assert answers[-1]["ok"]["total"] == 1
