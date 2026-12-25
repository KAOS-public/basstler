import pytest

from test_main import (
    NOTHING_TO_UNDO,
    UNDO,
    bad_name,
    delivery,
    entry,
    listing,
    move,
    not_enough,
    order,
    receive,
    stock,
    undone,
)
from test_shipping import ship


def limit(place, count):
    return {"do": "limit", "place": place, "count": count}


def limited(place, count):
    return {"ok": {"place": place, "limit": count}}


def full(room):
    return {"error": "place-full", "room": room}


def test_limit_answers_cleaned_place_and_limit(ask):
    assert ask(limit(" Shelf ", 10)) == limited("shelf", 10)


def test_limit_counts_all_items_of_that_place_only(ask):
    ask(limit("shelf", 10))
    ask(receive("tea", "shelf", 4))
    ask(receive("jam", "shelf", 3))
    assert ask(receive("salt", "SHELF", 4)) == full(3)
    assert ask(receive("salt", "shelf", 3)) == {"ok": {"count": 3}}
    assert ask(receive("tea", "shelf", 1)) == full(0)
    assert ask(receive("tea", "cellar", 1000)) == {"ok": {"count": 1000}}


def test_new_limit_replaces_the_old_one(ask):
    ask(limit("shelf", 1))
    ask(limit("shelf", 5))
    assert ask(receive("tea", "shelf", 5)) == {"ok": {"count": 5}}


def test_limit_below_content_moves_nothing_and_leaves_no_room(ask):
    ask(receive("tea", "shelf", 5))
    assert ask(limit("shelf", 2)) == limited("shelf", 2)
    assert ask(stock("tea")) == listing(("shelf", 5))
    assert ask(receive("tea", "shelf", 1)) == full(0)
    assert ask(move("tea", "shelf", "cellar", 4)) == {"ok": {"from": 1, "to": 4}}
    assert ask(receive("tea", "shelf", 2)) == full(1)


def test_refused_move_changes_nothing(ask):
    ask(receive("tea", "cellar", 5))
    ask(limit("shelf", 2))
    assert ask(move("tea", "cellar", "shelf", 3)) == full(2)
    assert ask(stock("tea")) == listing(("cellar", 5))
    assert ask(UNDO) == undone("limit")
    assert ask(move("tea", "cellar", "shelf", 3)) == {"ok": {"from": 2, "to": 3}}


def test_move_out_of_full_place_is_allowed(ask):
    ask(receive("tea", "shelf", 5))
    ask(limit("shelf", 1))
    assert ask(move("tea", "shelf", "cellar", 2)) == {"ok": {"from": 3, "to": 2}}


def test_delivery_is_refused_at_the_line_that_does_not_fit(ask):
    ask(limit("shelf", 10))
    ask(receive("salt", "shelf", 2))
    request_ = delivery("shelf", entry("tea", 5), entry("jam", 4), entry("tea", 1))
    assert ask(request_) == {**full(3), "line": 2}
    assert ask(stock("tea")) == listing()
    assert ask(UNDO) == undone("receive")


@pytest.mark.parametrize(
    "call, error",
    [
        (receive("?", "shelf", 5), bad_name("item")),
        (receive("tea", "shelf", 0), {"error": "bad-count", "field": "count"}),
        (move("tea", "shelf", "shelf", 1), {"error": "same-place"}),
        (move("tea", "cellar", "shelf", 9), not_enough(5)),
        (
            delivery("shelf", entry("tea", 5), entry("?", 1)),
            {**bad_name("item"), "line": 2},
        ),
    ],
)
def test_other_errors_come_first(ask, call, error):
    ask(receive("tea", "cellar", 5))
    ask(limit("shelf", 1))
    ask(receive("tea", "shelf", 1))
    assert ask(call) == error


@pytest.mark.parametrize(
    "taking",
    [
        {**receive("tea", "shelf", 2), "do": "take"},
        move("tea", "shelf", "cellar", 2),
        ship(1),
    ],
)
def test_undo_is_never_refused(ask, taking):
    ask(receive("tea", "shelf", 5))
    ask(order("ann", entry("tea", 2)))
    ask(limit("shelf", 1))
    assert "ok" in ask(taking)
    assert ask(UNDO) == undone(taking["do"])
    assert ask(stock("tea")) == listing(("shelf", 5))


def test_undo_restores_the_previous_limit(ask):
    ask(limit("shelf", 2))
    ask(limit("shelf", 9))
    assert ask(UNDO) == undone("limit")
    assert ask(receive("tea", "shelf", 3)) == full(2)
    assert ask(UNDO) == undone("limit")
    assert ask(receive("tea", "shelf", 3)) == {"ok": {"count": 3}}


@pytest.mark.parametrize("wrong", [0, -1, 1_000_001, 1.0, "1", True, None])
def test_wrong_limit_is_refused(ask, wrong):
    assert ask(limit("shelf", wrong)) == {"error": "bad-count", "field": "count"}
    assert ask(UNDO) == NOTHING_TO_UNDO


def test_limit_checks_place_before_count(ask):
    assert ask(limit("?", 0)) == bad_name("place")
