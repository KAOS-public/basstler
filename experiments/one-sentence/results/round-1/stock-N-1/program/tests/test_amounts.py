"""Tests the rule for amounts through the running program."""

import json

import pytest

from test_program import (move, receive, run, run_lines, stock, stock_answer,
                          take)

CALLS = [
    receive("tea", "shelf", 1),
    take("tea", "shelf", 1),
    move("tea", "shelf", "cellar", 1),
]


def bad_count(field="count"):
    return {"error": "bad-count", "field": field}


def assert_refused_without_change(*lines):
    answers = run_lines(
        json.dumps(receive("tea", "shelf", 2)),
        *lines,
        json.dumps(stock("tea")),
    )
    assert answers[1:] == [
        *[bad_count()] * len(lines), stock_answer(("shelf", 2))]


@pytest.mark.parametrize("call", CALLS)
@pytest.mark.parametrize("count", [
    0, -1, 1_000_001, 10**30, 5.0, 1.5, "1", "", True, False, None, [1],
    {"count": 1}, float("nan"), float("inf"),
])
def test_wrong_amount_is_refused_and_changes_nothing(call, count):
    assert_refused_without_change(json.dumps({**call, "count": count}))


@pytest.mark.parametrize("call", CALLS)
def test_missing_amount_is_refused_and_program_goes_on(call):
    without = {key: value for key, value in call.items() if key != "count"}
    assert_refused_without_change(json.dumps(without))


@pytest.mark.parametrize("call", CALLS)
@pytest.mark.parametrize("written", [
    "5.0", "1e0", "1E2", "-0", "9" * 5000, "-" + "9" * 5000,
])
def test_amount_is_judged_as_written(call, written):
    line = json.dumps({**call, "count": "?"}).replace('"?"', written)
    assert_refused_without_change(line)


def test_bounds_are_accepted():
    answers = run(
        receive("tea", "shelf", 1_000_000),
        receive("tea", "shelf", 1),
        move("tea", "shelf", "cellar", 1_000_000),
        take("tea", "cellar", 1_000_000),
    )
    assert answers == [
        {"ok": {"count": 1_000_000}},
        {"ok": {"count": 1_000_001}},
        {"ok": {"from": 1, "to": 1_000_000}},
        {"ok": {"count": 0}},
    ]


@pytest.mark.parametrize("request_, error, field", [
    (receive("?", "shelf", 0), "bad-name", "item"),
    (receive("tea", "?", 0), "bad-name", "place"),
    (take("tea", "?", 0), "bad-name", "place"),
    (move("tea", "?", "cellar", 0), "bad-name", "from"),
    (move("tea", "shelf", "?", 0), "bad-name", "to"),
])
def test_first_wrong_field_is_reported(request_, error, field):
    assert run(request_) == [{"error": error, "field": field}]


@pytest.mark.parametrize("request_", [
    take("tea", "attic", 1_000_001),
    move("tea", "attic", "shelf", 1_000_001),
    move("tea", "shelf", "shelf", 0),
])
def test_bad_amount_comes_before_other_refusals(request_):
    assert run(request_) == [bad_count()]
