"""Tests deliveries and the rules for lists in calls."""

import pytest

from commands import COMMANDS, Command, answer, carry_out
from replies import error, ok
from stock import Stock
from test_program import receive, run, stock, stock_answer

UNDO = {"do": "undo"}


def delivery(place, *lines):
    return {"do": "delivery", "place": place, "lines": list(lines)}


def entry(item, count):
    return {"item": item, "count": count}


def bad(code, field, **details):
    return {"error": code, "field": field, **details}


def test_delivery_answers_all_pieces_and_adds_up_repeated_items():
    answers = run(
        receive("tea", "shelf", 1),
        delivery(" Shelf", entry("tea", 5), entry("jam", 2), entry("TEA", 3)),
        stock("tea"),
        stock("jam"),
    )
    assert answers[1:] == [
        {"ok": {"pieces": 10}},
        stock_answer(("shelf", 9)),
        stock_answer(("shelf", 2)),
    ]


def test_one_undo_takes_back_the_whole_delivery():
    answers = run(
        delivery("shelf", entry("tea", 5), entry("jam", 2)),
        UNDO, {"do": "items"}, UNDO,
    )
    assert answers[1:] == [
        {"ok": {"undone": "delivery"}}, {"ok": []},
        {"error": "nothing-to-undo"},
    ]


@pytest.mark.parametrize("lines", [None, [], {}, "tea", 3, True])
def test_bad_list(lines):
    request = {"do": "delivery", "place": "shelf", "lines": lines}
    assert run(request) == [bad("bad-list", "lines")]


def test_missing_list():
    assert run({"do": "delivery", "place": "shelf"}) == [
        bad("bad-list", "lines")]


def test_place_is_checked_before_the_list():
    assert run({"do": "delivery", "place": "?", "lines": []}) == [
        bad("bad-name", "place")]


@pytest.mark.parametrize("wrong, problem", [
    (entry("?", 0), bad("bad-name", "item")),
    (entry("jam", 0), bad("bad-count", "count")),
    ({"item": "jam"}, bad("bad-count", "count")),
    ({}, bad("bad-name", "item")),
    (None, bad("bad-name", "item")),
    (["jam", 1], bad("bad-name", "item")),
])
def test_wrong_entry_is_reported_with_its_line_and_changes_nothing(
        wrong, problem):
    answers = run(
        delivery("shelf", entry("tea", 5), wrong, entry("?", 0)),
        stock("tea"),
        UNDO,
    )
    assert answers == [
        {**problem, "line": 2}, stock_answer(),
        {"error": "nothing-to-undo"},
    ]


def test_refused_entry_takes_back_the_earlier_ones(monkeypatch):
    # No delivery entry can be refused while being carried out, so a command
    # made up for this test shows what holds for every list.
    def refuse_second(shop, request):
        def run_entry(item):
            if item == "jam":
                return error("refused")
            return ok(shop.add(item, "shelf", 1))

        _, problem = carry_out(["tea", "jam"], run_entry)
        return problem

    monkeypatch.setitem(
        COMMANDS, "refuse", Command(refuse_second, (), changes=True))
    shop = Stock()
    answer(shop, receive("salt", "shelf", 1))
    assert answer(shop, {"do": "refuse"}) == error("refused", line=2)
    assert answer(shop, {"do": "items"}) == ok([{"item": "salt", "total": 1}])
    assert answer(shop, UNDO) == ok({"undone": "receive"})
    assert answer(shop, UNDO) == error("nothing-to-undo")
