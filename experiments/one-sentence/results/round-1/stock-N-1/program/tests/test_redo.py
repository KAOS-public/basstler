"""Tests making undone changes again."""

import pytest

from commands import answer
from stock import Stock
from test_program import move, receive, run, stock, stock_answer, take
from test_undo import CHANGES, NOTHING, SETUP, UNDO, kept, undone

REDO = {"do": "redo"}
NO_REDO = {"error": "nothing-to-redo"}


def redone(command):
    return {"ok": {"redone": command}}


def limit(place, count):
    return {"do": "limit", "place": place, "count": count}


def minimum(item, count):
    return {"do": "minimum", "item": item, "count": count}


@pytest.mark.parametrize("name", CHANGES)
def test_redo_restores_everything_kept(name):
    shop = Stock()
    for request_ in SETUP:
        answer(shop, request_)
    first = answer(shop, CHANGES[name])
    assert "ok" in first
    # Making the change again warns of the same items as making it did.
    warning = {key: value for key, value in first.items() if key == "low"}
    after = kept(shop)
    # Twice, as a change brought back can be taken back again.
    for _ in range(2):
        assert answer(shop, UNDO) == undone(name)
        assert answer(shop, REDO) == {**redone(name), **warning}
        assert kept(shop) == after


def test_redo_brings_changes_back_in_turn():
    answers = run(
        receive("tea", "shelf", 3),
        move("tea", "shelf", "cellar", 1),
        take("tea", "cellar", 1),
        UNDO, UNDO, UNDO,
        REDO, stock("tea"),
        REDO, stock("tea"),
        REDO, stock("tea"),
        REDO,
    )
    assert answers[6:] == [
        redone("receive"), stock_answer(("shelf", 3)),
        redone("move"), stock_answer(("cellar", 1), ("shelf", 2)),
        redone("take"), stock_answer(("shelf", 2)),
        NO_REDO,
    ]


@pytest.mark.parametrize("requests", [
    [],
    [receive("tea", "shelf", 1)],
    [UNDO],
])
def test_nothing_to_redo(requests):
    assert run(*requests, REDO)[-1] == NO_REDO


@pytest.mark.parametrize("request_", [
    receive("salt", "attic", 1),
    minimum("tea", 0),
])
def test_a_new_change_ends_redo(request_):
    answers = run(receive("tea", "shelf", 2), receive("tea", "shelf", 1),
                  UNDO, UNDO, REDO, request_, REDO, UNDO, UNDO, UNDO)
    name = request_["do"]
    assert answers[-4:] == [
        NO_REDO, undone(name), undone("receive"), NOTHING]


@pytest.mark.parametrize("request_", [
    stock("tea"),
    {"do": "items"},
    take("tea", "shelf", 9),
    receive("?", "shelf", 1),
    {"do": "delivery", "place": "shelf", "lines": [
        {"item": "tea", "count": 1}, {"item": "tea", "count": 0}]},
    {"do": "sell"},
])
def test_questions_and_errors_keep_redo(request_):
    answers = run(receive("tea", "shelf", 2), UNDO, request_, REDO)
    assert answers[-1] == redone("receive")


def test_redo_is_not_stopped_by_a_limit():
    # The limit is set before the changes, and undo leaves the place over it.
    answers = run(
        receive("tea", "shelf", 5),
        limit("shelf", 2),
        take("tea", "shelf", 4),
        UNDO, REDO, UNDO, UNDO, UNDO, REDO, REDO, stock("tea"),
    )
    assert answers[-3:] == [
        redone("receive"), redone("limit"), stock_answer(("shelf", 5))]


def test_redo_warns_of_low_stock():
    answers = run(receive("tea", "shelf", 5), minimum("tea", 3),
                  take("tea", "shelf", 4), UNDO, REDO)
    assert answers[-1] == {**redone("take"), "low": ["tea"]}
