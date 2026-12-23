"""Full places: the command limit."""

import pytest
from test_delivery import delivery, entry
from test_listings import ITEMS, at_place, in_all, place
from test_main import (
    bad_count,
    bad_name,
    move,
    places,
    receive,
    run,
    short_of,
    stock,
    take,
)
from test_orders import order
from test_shipping import ship
from test_undo import NOTHING, UNDO, undone


def limit(where, count):
    return {"do": "limit", "place": where, "count": count}


def limited(where, count):
    return {"ok": {"place": where, "limit": count}}


def full(room):
    return {"error": "place-full", "room": room}


def counted(count):
    return {"ok": {"count": count}}


def test_limit_answers_with_the_normalized_place():
    assert run(limit(" Shelf ", 10)) == [limited("shelf", 10)]


def test_a_place_may_be_filled_up_to_its_limit():
    answers = run(
        limit("shelf", 10),
        receive("tea", "shelf", 7),
        receive("jam", "SHELF", 4),
        receive("jam", "shelf", 3),
        receive("ale", "shelf", 1),
        place("shelf"),
    )
    assert answers[2:] == [
        full(3),
        counted(3),
        full(0),
        at_place(("jam", 3), ("tea", 7)),
    ]


def test_other_places_hold_any_number():
    answers = run(limit("shelf", 1), receive("tea", "cellar", 1_000_000))
    assert answers[1] == counted(1_000_000)


@pytest.mark.parametrize("new, answer", [(2, full(2)), (20, counted(5))])
def test_a_new_limit_replaces_the_old_one(new, answer):
    answers = run(limit("shelf", 10), limit("shelf", new), receive("tea", "shelf", 5))
    assert answers[2] == answer


def test_a_limit_below_the_content_moves_nothing():
    answers = run(
        receive("tea", "shelf", 5),
        limit("shelf", 2),
        stock("tea"),
        receive("tea", "shelf", 1),
        take("tea", "shelf", 1),
        move("tea", "shelf", "cellar", 1),
        receive("tea", "shelf", 1),
    )
    assert answers[1:] == [
        limited("shelf", 2),
        places(shelf=5),
        full(0),
        counted(4),
        {"ok": {"from": 3, "to": 1}},
        full(0),
    ]


def test_a_refused_move_changes_nothing():
    answers = run(
        receive("tea", "cellar", 5),
        limit("shelf", 3),
        move("tea", "cellar", "shelf", 4),
        stock("tea"),
        *[UNDO] * 3,
    )
    assert answers[2:] == [
        full(3),
        places(cellar=5),
        undone("limit"),
        undone("receive"),
        NOTHING,
    ]


def test_a_delivery_reports_the_room_left_by_earlier_lines():
    answers = run(
        limit("shelf", 10),
        delivery("shelf", entry("tea", 7), entry("jam", 4)),
        ITEMS,
        UNDO,
        UNDO,
    )
    assert answers[1:] == [full(3), in_all(), undone("limit"), NOTHING]


def test_a_delivery_may_fill_the_place():
    answers = run(
        limit("shelf", 3), delivery("shelf", entry("tea", 2), entry("tea", 1))
    )
    assert answers[1] == {"ok": {"pieces": 3}}


@pytest.mark.parametrize(
    "call, error",
    [
        (receive("tea", "shelf", 0), bad_count()),
        (receive("?", "shelf", 5), bad_name("item")),
        (move("tea", "shelf", "shelf", 5), {"error": "same-place"}),
        (move("tea", "cellar", "shelf", 5), short_of(0)),
        (
            delivery("shelf", entry("tea", 5), entry("tea", 0)),
            {**bad_count(), "line": 2},
        ),
    ],
)
def test_other_errors_win(call, error):
    assert run(limit("shelf", 1), call)[1] == error


def test_low_items_are_not_reported_for_a_refused_call():
    minimum = {"do": "minimum", "item": "tea", "count": 5}
    answers = run(
        receive("tea", "cellar", 5),
        minimum,
        limit("shelf", 1),
        move("tea", "cellar", "shelf", 2),
    )
    assert answers[-1] == full(1)


def test_shipping_takes_from_a_place_over_its_limit():
    answers = run(
        receive("tea", "shelf", 5),
        limit("shelf", 1),
        order("ann", entry("tea", 2)),
        ship(1),
        stock("tea"),
    )
    assert answers[-1] == places(shelf=3)


@pytest.mark.parametrize(
    "removal",
    [take("tea", "shelf", 5), move("tea", "shelf", "cellar", 5)],
)
def test_undo_may_exceed_the_limit(removal):
    answers = run(
        receive("tea", "shelf", 5),
        limit("shelf", 1),
        removal,
        UNDO,
        stock("tea"),
        receive("tea", "shelf", 1),
    )
    assert answers[3:] == [undone(removal["do"]), places(shelf=5), full(0)]


@pytest.mark.parametrize(
    "bad_limit, error",
    [
        (limit("?", 0), bad_name("place")),
        (limit("shelf", 0), bad_count()),
        (limit("shelf", -1), bad_count()),
        (limit("shelf", 1.0), bad_count()),
        (limit("shelf", True), bad_count()),
        (limit("shelf", 1_000_001), bad_count()),
        ({"do": "limit", "place": "shelf"}, bad_count()),
    ],
)
def test_wrong_limit(bad_limit, error):
    assert run(bad_limit, UNDO) == [error, NOTHING]
