import pytest

from test_limits import full, limit
from test_low_stock import minimum
from test_main import NOTHING_TO_UNDO, UNDO, bad_name, listing, receive, stock
from test_main import take, undone
from test_redo import REDO, redone


def close(place, to):
    return {"do": "close-place", "place": place, "to": to}


def moved(*pairs):
    return {"ok": {"moved": [{"item": item, "count": count} for item, count in pairs]}}


def test_brings_everything_and_lists_it_by_name(ask):
    ask(receive("tea", "cellar", 5))
    ask(receive("jam", "cellar", 2))
    ask(receive("tea", "shelf", 1))
    ask(receive("salt", "attic", 4))
    assert ask(close(" Cellar ", "SHELF")) == moved(("jam", 2), ("tea", 5))
    assert ask(stock("tea")) == listing(("shelf", 6))
    assert ask(stock("jam")) == listing(("shelf", 2))
    assert ask(stock("salt")) == listing(("attic", 4))


def test_sorts_by_character_codes(ask):
    for item in ["ab", "a1", "a-b", "a"]:
        ask(receive(item, "cellar", 1))
    expected = moved(("a", 1), ("a-b", 1), ("a1", 1), ("ab", 1))
    assert ask(close("cellar", "shelf")) == expected


def test_leaves_out_items_that_are_gone(ask):
    ask(receive("tea", "cellar", 1))
    ask(take("tea", "cellar", 1))
    assert ask(close("cellar", "shelf")) == moved()


def test_removes_the_limit_and_the_name_can_be_used_again(ask):
    ask(limit("cellar", 3))
    ask(receive("tea", "cellar", 3))
    ask(close("cellar", "shelf"))
    assert ask(receive("tea", "cellar", 100)) == {"ok": {"count": 100}}
    ask(limit("cellar", 101))
    assert ask(receive("tea", "cellar", 2)) == full(1)


def test_removes_the_limit_of_an_empty_place(ask):
    ask(limit("cellar", 1))
    assert ask(close("cellar", "shelf")) == moved()
    assert ask(receive("tea", "cellar", 2)) == {"ok": {"count": 2}}


def test_keeps_the_limit_of_the_target(ask):
    ask(limit("shelf", 5))
    ask(receive("tea", "cellar", 5))
    assert ask(close("cellar", "shelf")) == moved(("tea", 5))
    assert ask(receive("tea", "shelf", 1)) == full(0)


def test_refused_as_a_whole_if_not_all_fits(ask):
    ask(receive("jam", "cellar", 2))
    ask(receive("tea", "cellar", 5))
    ask(limit("cellar", 7))
    ask(receive("salt", "shelf", 1))
    ask(limit("shelf", 5))
    assert ask(close("cellar", "shelf")) == full(4)
    assert ask(stock("jam")) == listing(("cellar", 2))
    assert ask(stock("tea")) == listing(("cellar", 5))
    assert ask(receive("tea", "cellar", 1)) == full(0)
    assert ask(UNDO) == undone("limit")


def test_nothing_to_move_into_an_overfull_place(ask):
    ask(receive("tea", "shelf", 5))
    ask(limit("shelf", 1))
    assert ask(close("cellar", "shelf")) == moved()


@pytest.mark.parametrize("stored", [0, 3])
def test_same_place_is_refused(ask, stored):
    if stored:
        ask(receive("tea", "shelf", stored))
    assert ask(close("shelf", " Shelf")) == {"error": "same-place"}


@pytest.mark.parametrize(
    "call, field",
    [(close("?", "?"), "place"), (close("shelf", None), "to")],
)
def test_wrong_names_are_refused(ask, call, field):
    assert ask(call) == bad_name(field)
    assert ask(UNDO) == NOTHING_TO_UNDO


def test_undo_and_redo_as_one_change(ask):
    ask(limit("cellar", 7))
    ask(receive("jam", "cellar", 2))
    ask(receive("tea", "cellar", 5))
    ask(close("cellar", "shelf"))
    assert ask(UNDO) == undone("close-place")
    assert ask(stock("jam")) == listing(("cellar", 2))
    assert ask(stock("tea")) == listing(("cellar", 5))
    assert ask(receive("tea", "cellar", 1)) == full(0)
    assert ask(REDO) == redone("close-place")
    assert ask(stock("tea")) == listing(("shelf", 5))
    assert ask(receive("tea", "cellar", 8)) == {"ok": {"count": 8}}


def test_does_not_make_items_low(ask):
    ask(receive("tea", "cellar", 5))
    ask(minimum("tea", 5))
    assert ask(close("cellar", "shelf")) == moved(("tea", 5))
