"""Several items at once: the command delivery, and lists in calls."""

import pytest
from test_listings import ITEMS, in_all
from test_main import bad_count, bad_name, places, receive, run, stock
from test_undo import NOTHING, UNDO, undone

import commands
from fields import AMOUNT
from stock import Stock


def delivery(place, *entries):
    return {"do": "delivery", "place": place, "lines": list(entries)}


def entry(item, count):
    return {"item": item, "count": count}


def delivered(pieces):
    return {"ok": {"pieces": pieces}}


BAD_LIST = {"error": "bad-list", "field": "lines"}


def test_delivery_stores_every_entry():
    answers = run(
        delivery("shelf", entry("tea", 5), entry("jam", 2)),
        stock("tea"),
        ITEMS,
    )
    assert answers == [delivered(7), places(shelf=5), in_all(("jam", 2), ("tea", 5))]


def test_an_item_may_occur_several_times():
    answers = run(
        receive("tea", "shelf", 1),
        delivery(" Shelf", entry("tea", 2), entry(" TEA ", 3)),
        stock("tea"),
    )
    assert answers[1:] == [delivered(5), places(shelf=6)]


def test_undo_takes_back_the_whole_delivery():
    answers = run(
        delivery("shelf", entry("tea", 2), entry("jam", 1), entry("tea", 3)),
        UNDO,
        ITEMS,
        UNDO,
    )
    assert answers[1:] == [undone("delivery"), in_all(), NOTHING]


@pytest.mark.parametrize("lines", [None, [], {}, {"item": "tea"}, "tea", "", 1, True])
def test_bad_list(lines):
    assert run({**delivery("shelf"), "lines": lines}) == [BAD_LIST]


def test_missing_list():
    assert run({"do": "delivery", "place": "shelf"}) == [BAD_LIST]


def test_place_is_checked_before_the_list():
    missing = {"do": "delivery"}
    wrong_entry = delivery("?", entry("?", 0))
    assert run(missing, wrong_entry) == [bad_name("place")] * 2


@pytest.mark.parametrize(
    "wrong, error",
    [
        (entry("?", 1), bad_name("item")),
        (entry("?", 0), bad_name("item")),
        (entry("tea", 0), bad_count()),
        ({"item": "tea"}, bad_count()),
        ({}, bad_name("item")),
        (None, bad_name("item")),
        (5, bad_name("item")),
        ("tea", bad_name("item")),
        ([], bad_name("item")),
    ],
)
def test_a_wrong_entry_changes_nothing(wrong, error):
    answers = run(
        delivery("shelf", entry("tea", 1), wrong, entry("?", 0)),
        ITEMS,
        UNDO,
    )
    assert answers == [{**error, "line": 2}, in_all(), NOTHING]


def write_then_fail(stock, request):
    stock.add("tea", "shelf", 1)
    return {"error": "too-late"}


@pytest.mark.parametrize("effect", [commands.CHANGES, commands.LEAVES])
def test_any_error_answer_changes_nothing(monkeypatch, effect):
    command = (write_then_fail, {"count": AMOUNT}, effect)
    monkeypatch.setitem(commands.COMMANDS, "fail", command)
    kept = Stock()
    reply = commands.answer(kept, {"do": "fail", "count": 1})
    assert reply == {"error": "too-late"}
    assert kept.totals() == []
    assert kept.history.undo() is None
