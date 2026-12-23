"""Tests the rule for names through the running program."""

import pytest

from test_program import (move, not_enough, receive, run, stock,
                          stock_answer, take)


def bad_name(field):
    return {"error": "bad-name", "field": field}


def test_spellings_of_a_name_mean_the_same():
    answers = run(
        receive("Tea", " Shelf", 5),
        receive(" tea", "SHELF  ", 1),
        take("TEA", "shelf", 2),
        move("tEa ", "  shELF", "Cellar ", 1),
        stock(" TeA "),
    )
    assert answers == [
        {"ok": {"count": 5}},
        {"ok": {"count": 6}},
        {"ok": {"count": 4}},
        {"ok": {"from": 3, "to": 1}},
        stock_answer(("cellar", 1), ("shelf", 3)),
    ]


@pytest.mark.parametrize("name", [
    "a", "z9", "green-tea-", "a" * 20, "  " + "A" * 20 + "  ",
])
def test_good_name_is_accepted(name):
    answers = run(receive("tea", name, 1), stock("tea"))
    assert answers[-1] == stock_answer((name.strip().lower(), 1))


@pytest.mark.parametrize("name", [
    "", "   ", "a" * 21, "1tea", "-tea", "green tea", "green_tea", "tea.",
    "\ttea", "tea\n", "tea\r", "\u00a0tea", "thé", "Äpfel",
    "\u212a",  # Kelvin sign, whose small form is k
    "\u0130",  # capital I with dot
    "a\u0663",  # a digit, but not one of 0 to 9
    None, 5, True, ["tea"], {"name": "tea"},
])
def test_bad_name_is_refused(name):
    assert run(stock(name)) == [bad_name("item")]


@pytest.mark.parametrize("request_, field", [
    (receive("tea", "shelf", 1), "item"),
    (receive("tea", "shelf", 1), "place"),
    (take("tea", "shelf", 1), "item"),
    (take("tea", "shelf", 1), "place"),
    (move("tea", "shelf", "cellar", 1), "item"),
    (move("tea", "shelf", "cellar", 1), "from"),
    (move("tea", "shelf", "cellar", 1), "to"),
    (stock("tea"), "item"),
])
def test_wrong_or_missing_name_is_reported_and_changes_nothing(
        request_, field):
    missing = {key: value for key, value in request_.items() if key != field}
    answers = run(
        receive("tea", "shelf", 2),
        {**request_, field: "?"},
        missing,
        stock("tea"),
    )
    assert answers[1:] == [
        bad_name(field), bad_name(field), stock_answer(("shelf", 2))]


@pytest.mark.parametrize("request_, field", [
    (receive("?", "?", 1), "item"),
    (take("?", "?", 1), "item"),
    (move("?", "?", "?", 1), "item"),
    (move("tea", "?", "?", 1), "from"),
])
def test_first_wrong_name_is_reported(request_, field):
    assert run(request_) == [bad_name(field)]


def test_bad_name_comes_before_other_refusals():
    answers = run(take("tea", "?", 9), move("?", "shelf", "shelf", 9))
    assert answers == [bad_name("place"), bad_name("item")]


def test_move_compares_names_for_same_place():
    answers = run(move("tea", "Shelf", " shelf ", 1))
    assert answers == [{"error": "same-place"}]


def test_not_enough_counts_under_the_name():
    answers = run(receive("tea", "shelf", 2), take("TEA", "Shelf ", 3))
    assert answers[-1] == not_enough(2)


@pytest.mark.parametrize("command", ["Stock", " stock", "STOCK"])
def test_command_is_not_a_name(command):
    answers = run({"do": command, "item": "tea"})
    assert answers == [{"error": "unknown-command"}]
