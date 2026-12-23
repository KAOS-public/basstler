"""Tests taking back changes."""

import copy

import pytest

from commands import COMMANDS, answer
from stock import Stock
from test_program import move, receive, run, stock, stock_answer, take

UNDO = {"do": "undo"}
NOTHING = {"error": "nothing-to-undo"}

# For every command that changes something, a call that succeeds after SETUP.
SETUP = [
    receive("tea", "shelf", 6),
    {"do": "order", "customer": "bob", "lines": [{"item": "tea", "count": 1}]},
    {"do": "order", "customer": "eve", "lines": [{"item": "tea", "count": 1}]},
    {"do": "ship", "order": 2},
    {"do": "recipe", "kit": "box", "parts": [{"item": "tea", "count": 2}]},
]
CHANGES = {
    "receive": receive("salt", "attic", 1),
    "take": take("tea", "shelf", 5),
    "move": move("tea", "shelf", "cellar", 2),
    "close-place": {"do": "close-place", "place": "shelf", "to": "cellar"},
    "delivery": {"do": "delivery", "place": "shelf", "lines": [
        {"item": "tea", "count": 1}, {"item": "jam", "count": 2},
        {"item": "tea", "count": 3}]},
    "order": {"do": "order", "customer": "ann", "lines": [
        {"item": "tea", "count": 2}]},
    "ship": {"do": "ship", "order": 1},
    "cancel": {"do": "cancel", "order": 1},
    "return": {"do": "return", "order": 2, "item": "tea", "count": 1,
               "place": "attic"},
    "minimum": {"do": "minimum", "item": "tea", "count": 9},
    "price": {"do": "price", "item": "tea", "price": 250},
    "discount": {"do": "discount", "item": "tea", "from": 2, "percent": 10},
    "limit": {"do": "limit", "place": "shelf", "count": 9},
    "recipe": {"do": "recipe", "kit": "box", "parts": [
        {"item": "jam", "count": 1}]},
    "build": {"do": "build", "kit": "box", "place": "shelf", "count": 2},
}


def undone(command):
    return {"ok": {"undone": command}}


def kept(shop):
    """Return a copy of everything the shop keeps, apart from its history."""
    return copy.deepcopy(
        {key: value for key, value in vars(shop).items() if key != "history"})


def test_every_changing_command_has_a_sample_call():
    changing = {name for name, command in COMMANDS.items() if command.changes}
    assert set(CHANGES) == changing


@pytest.mark.parametrize("name", CHANGES)
def test_undo_restores_everything_kept(name):
    shop = Stock()
    for request_ in SETUP:
        answer(shop, request_)
    before = kept(shop)
    assert "ok" in answer(shop, CHANGES[name])
    assert answer(shop, UNDO) == undone(name)
    assert kept(shop) == before


def test_undo_goes_back_to_the_start():
    answers = run(
        receive("tea", "shelf", 3),
        move("tea", "shelf", "cellar", 1),
        take("tea", "cellar", 1),
        UNDO, stock("tea"),
        UNDO, stock("tea"),
        UNDO, stock("tea"),
        UNDO,
    )
    assert answers[3:] == [
        undone("take"), stock_answer(("cellar", 1), ("shelf", 2)),
        undone("move"), stock_answer(("shelf", 3)),
        undone("receive"), stock_answer(),
        NOTHING,
    ]


@pytest.mark.parametrize("request_", [
    stock("tea"),
    {"do": "items"},
    {"do": "place", "place": "shelf"},
    take("tea", "shelf", 9),
    move("tea", "shelf", "shelf", 1),
    receive("?", "shelf", 1),
    receive("tea", "shelf", 0),
    {"do": "sell"},
])
def test_undo_passes_over_calls_that_change_nothing(request_):
    answers = run(receive("tea", "shelf", 2), request_, UNDO, UNDO)
    assert answers[-2:] == [undone("receive"), NOTHING]


def test_refused_undo_is_no_change_and_later_changes_can_be_undone():
    answers = run(UNDO, receive("tea", "shelf", 1), UNDO, UNDO,
                  receive("tea", "attic", 2), UNDO, stock("tea"))
    assert answers == [
        NOTHING, {"ok": {"count": 1}}, undone("receive"), NOTHING,
        {"ok": {"count": 2}}, undone("receive"), stock_answer(),
    ]


def test_there_is_no_limit():
    changes = [receive("tea", "shelf", 1)] * 2000
    answers = run(*changes, *[UNDO] * 2001, stock("tea"))
    assert answers[2000:] == [
        *[undone("receive")] * 2000, NOTHING, stock_answer()]
