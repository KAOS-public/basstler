"""Tests of the limit of a place."""

import pytest

from test_main import UNDO, move, receive, run, take


def limit(place, count):
    return {"do": "limit", "place": place, "count": count}


def delivery(place, *lines):
    return {"do": "delivery", "place": place,
            "lines": [{"item": item, "count": count} for item, count in lines]}


def full(room, **details):
    return {"error": "place-full", "room": room, **details}


def test_the_example_of_the_requirement():
    assert run(limit(" Shelf", 10)) == [
        {"ok": {"place": "shelf", "limit": 10}}]


def test_all_items_together_fill_a_place_up_to_its_limit():
    assert run(
        limit("shelf", 10),
        receive("tea", "shelf", 7),
        receive("jam", "shelf", 4),
        receive("jam", "shelf", 3),
        receive("tea", "shelf", 1),
        receive("tea", "cellar", 100),
    )[2:] == [
        full(3), {"ok": {"count": 3}}, full(0), {"ok": {"count": 100}}]


def test_a_new_limit_replaces_the_old_one_and_moves_nothing():
    assert run(
        receive("tea", "shelf", 5),
        limit("shelf", 2),
        receive("tea", "shelf", 1),
        take("tea", "shelf", 1),
        limit("shelf", 6),
        receive("tea", "shelf", 2),
    )[2:] == [
        full(0),
        {"ok": {"count": 4}},
        {"ok": {"place": "shelf", "limit": 6}},
        {"ok": {"count": 6}},
    ]


def test_a_refused_move_changes_nothing():
    assert run(
        receive("tea", "cellar", 5),
        limit("shelf", 3),
        move("tea", "cellar", "shelf", 4),
        move("tea", "cellar", "shelf", 3),
        UNDO,
    )[2:] == [
        full(3), {"ok": {"from": 2, "to": 3}}, {"ok": {"undone": "move"}}]


@pytest.mark.parametrize("request_, error", [
    (move("tea", "shelf", "shelf", 1), {"error": "same-place"}),
    (move("tea", "cellar", "shelf", 9), {"error": "not-enough", "have": 2}),
    (receive("tea", "shelf", 0), {"error": "bad-count", "field": "count"}),
    (delivery("shelf", ("tea", 9), ("1", 1)),
     {"error": "bad-name", "field": "item", "line": 2}),
])
def test_another_error_is_reported_first(request_, error):
    assert run(
        receive("tea", "cellar", 2),
        receive("tea", "shelf", 2),
        limit("shelf", 1),
        request_,
    )[-1] == error


def test_a_delivery_is_refused_at_the_line_that_does_not_fit():
    assert run(
        limit("shelf", 5),
        delivery("shelf", ("tea", 3), ("jam", 3)),
        {"do": "items"},
        delivery("shelf", ("tea", 3), ("jam", 2)),
    )[1:] == [full(2, line=2), {"ok": []}, {"ok": {"pieces": 5}}]


def test_undo_is_never_refused_and_takes_back_limits():
    assert run(
        receive("tea", "shelf", 5),
        take("tea", "shelf", 4),
        limit("shelf", 1),
        UNDO,   # the limit
        UNDO,   # the take
        limit("shelf", 5),
        take("tea", "shelf", 4),
        limit("shelf", 2),
        limit("shelf", 1),
        UNDO,   # back to 2
        receive("tea", "shelf", 2),
    )[-1] == full(1)


def test_undo_may_fill_a_place_over_its_limit():
    assert run(
        limit("shelf", 9),
        receive("tea", "shelf", 5),
        limit("shelf", 2),
        take("tea", "shelf", 5),
        UNDO,
        {"do": "place", "place": "shelf"},
    )[-2:] == [
        {"ok": {"undone": "take"}},
        {"ok": [{"item": "tea", "count": 5}]},
    ]


@pytest.mark.parametrize("count", [0, 1_000_001, 1.0, "1", True, None])
def test_wrong_fields_are_refused(count):
    assert run(limit("shelf", count), limit("1", count)) == [
        {"error": "bad-count", "field": "count"},
        {"error": "bad-name", "field": "place"},
    ]
