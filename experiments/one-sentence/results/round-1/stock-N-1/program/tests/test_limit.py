"""Tests limits of places."""

import pytest

from test_delivery import delivery, entry
from test_program import (
    move, not_enough, receive, run, stock, stock_answer, take)
from test_undo import UNDO, undone


def limit(place, count):
    return {"do": "limit", "place": place, "count": count}


def limit_set(place, count):
    return {"ok": {"place": place, "limit": count}}


def full(room, **extra):
    return {"error": "place-full", "room": room, **extra}


def count_now(count):
    return {"ok": {"count": count}}


def test_limit_counts_all_items_and_may_be_reached():
    answers = run(
        limit(" Shelf ", 10),
        receive("tea", "shelf", 7),
        receive("jam", "shelf", 4),
        receive("jam", "shelf", 3),
        receive("tea", "shelf", 1),
        receive("tea", "attic", 100),
    )
    assert answers == [
        limit_set("shelf", 10), count_now(7), full(3), count_now(3),
        full(0), count_now(100),
    ]


def test_new_limit_replaces_the_old_one():
    answers = run(
        limit("shelf", 1), limit("shelf", 3), receive("tea", "shelf", 3))
    assert answers[-1] == count_now(3)


def test_limit_below_content_moves_nothing_and_allows_taking():
    answers = run(
        receive("tea", "shelf", 5),
        limit("shelf", 2),
        stock("tea"),
        receive("tea", "shelf", 1),
        take("tea", "shelf", 1),
        move("tea", "shelf", "attic", 1),
    )
    assert answers[2:] == [
        stock_answer(("shelf", 5)), full(0), count_now(4),
        {"ok": {"from": 3, "to": 1}},
    ]


def test_refused_move_changes_nothing_and_is_no_change():
    answers = run(
        receive("tea", "attic", 5),
        limit("shelf", 2),
        move("tea", "attic", "shelf", 3),
        stock("tea"),
        UNDO,
    )
    assert answers[2:] == [full(2), stock_answer(("attic", 5)), undone("limit")]


@pytest.mark.parametrize("request_, expected", [
    (move("tea", "attic", "shelf", 9), not_enough(5)),
    (move("tea", "shelf", "shelf", 1), {"error": "same-place"}),
    (receive("tea", "shelf", 0), {"error": "bad-count", "field": "count"}),
    (delivery("shelf", entry("tea", 5), entry("?", 1)),
     {"error": "bad-name", "field": "item", "line": 2}),
])
def test_other_errors_come_first(request_, expected):
    answers = run(receive("tea", "attic", 5), limit("shelf", 1), request_)
    assert answers[-1] == expected


def test_delivery_room_is_what_is_left_at_that_line():
    answers = run(
        limit("shelf", 10),
        delivery("shelf", entry("tea", 6), entry("jam", 5), entry("tea", 1)),
        stock("tea"),
        delivery("shelf", entry("tea", 6), entry("jam", 4)),
    )
    assert answers[1:] == [
        full(4, line=2), stock_answer(), {"ok": {"pieces": 10}}]


@pytest.mark.parametrize("count", [0, 1_000_001, "5", None])
def test_limit_must_be_an_amount(count):
    assert run(limit("shelf", count)) == [
        {"error": "bad-count", "field": "count"}]


def test_limit_checks_the_place_first():
    assert run(limit("?", 0)) == [{"error": "bad-name", "field": "place"}]


def test_undo_is_never_refused():
    answers = run(
        receive("tea", "shelf", 5),
        limit("shelf", 5),
        take("tea", "shelf", 4),
        limit("shelf", 1),
        receive("tea", "attic", 1),
        UNDO, UNDO, UNDO,
        stock("tea"),
    )
    assert answers[-3:] == [
        undone("limit"), undone("take"), stock_answer(("shelf", 5))]


def test_undo_over_a_lower_limit():
    answers = run(
        limit("shelf", 9),
        receive("tea", "shelf", 5),
        limit("shelf", 1),
        take("tea", "shelf", 5),
        UNDO,
        stock("tea"),
    )
    assert answers[-2:] == [undone("take"), stock_answer(("shelf", 5))]


def test_undo_of_a_first_limit_removes_it():
    answers = run(limit("shelf", 1), UNDO, receive("tea", "shelf", 2))
    assert answers[-1] == count_now(2)
