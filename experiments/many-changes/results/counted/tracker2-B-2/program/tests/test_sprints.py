"""Sprints, the items planned into them and their capacity."""

import pytest

from test_limits import OK
from test_items import entry, refused, send  # noqa: F401

FULL = refused("sprint_full")


@pytest.fixture
def may(send):
    """Sprint may (capacity 10) has item 1 (6 hours); item 2 (5) is free."""
    send("add_sprint", sprint="may", capacity=10)
    for item, hours in ((1, 6), (2, 5)):
        send("create", title="a")
        send("set_estimate", item=item, hours=hours)
    send("plan", item=1, sprint="may")
    return send


def sprint(send, **fields):
    answer = send("sprint", sprint="may", **fields)
    numbers = [item["item"] for item in answer["items"]]
    return numbers, answer["hours"], answer["progress"]


def field(send, name, item):
    return send("show", item=item)[name]


@pytest.mark.parametrize("name, capacity", [
    ("may", -1), ("may", 1.5), ("may", "4"), ("may", True), ("may", None),
    (" ", 1), ("x" * 13, 1)])
def test_bad_add_sprint(send, name, capacity):
    assert send("add_sprint", sprint=name, capacity=capacity, by="bo") == (
        refused("bad_value"))


def test_add_sprint_names(send):
    assert send("add_sprint", sprint=" may ", capacity=0.0) == OK
    assert send("add_sprint", sprint="may", capacity=1) == refused("exists")
    assert send("add_sprint", sprint="May", capacity=1) == OK
    assert send("add_sprint", sprint="may", capacity=1, by="bo") == refused(
        "unknown_user")


def test_plan_is_shown_and_journaled(may):
    assert field(may, "sprint", 2) is None
    may("plan", item=1, sprint=" may ")
    assert may("plan", item=1, sprint=None) == OK
    assert field(may, "sprint", 1) is None
    assert may("journal", item=1)["entries"][:2] == [
        entry("sprint", "may", None), entry("sprint", None, "may")]


def test_order_of_errors(may):
    assert may("plan", item=9, sprint="no") == refused("unknown_item")
    assert may("plan", item=1, sprint="no") == refused("unknown_sprint")
    assert may("plan", item=1, sprint="no", by="bo") == refused(
        "unknown_user")
    assert may("sprint", sprint="no", first=0) == refused("bad_value")
    assert may("sprint", sprint="no") == refused("unknown_sprint")
    may("close", item=2)
    may("archive", item=2)
    assert may("plan", item=2, sprint="no") == refused("unknown_sprint")
    assert may("plan", item=2, sprint=None) == refused("archived")


def test_sprint_answer(may):
    may("set_estimate", item=2, hours=4)
    may("plan", item=2, sprint="may")
    may("set_priority", item=2, priority=5)
    assert sprint(may) == ([2, 1], 10, 0)
    may("close", item=2)
    assert sprint(may, first=1) == ([2], 6, 50)
    may("archive", item=2)
    assert sprint(may) == ([1], 6, 0)


def test_empty_sprint(send):
    send("add_sprint", sprint="may", capacity=0)
    assert sprint(send) == ([], 0, 100)


def test_plan_over_capacity_changes_nothing(may):
    before = may("journal", item=2)
    assert may("plan", item=2, sprint="may") == FULL
    assert field(may, "sprint", 2) is None
    assert may("journal", item=2) == before
    may("set_estimate", item=2, hours=4)
    assert may("plan", item=2, sprint="may") == OK


def test_set_estimate_over_capacity(may):
    assert may("set_estimate", item=1, hours=11) == FULL
    assert field(may, "estimate", 1) == 6
    assert may("set_estimate", item=1, hours=10)["before"] == 6


@pytest.fixture
def refilled(may):
    """Item 1 is done; item 2 has taken its room in the sprint."""
    may("close", item=1)
    may("plan", item=2, sprint="may")
    return may


def test_done_items_take_no_room(refilled):
    assert sprint(refilled) == ([1, 2], 5, 50)
    assert refilled("set_estimate", item=1, hours=99)["ok"]


@pytest.mark.parametrize("do, fields", [
    ("reopen", {"item": 1}),
    ("create", {"title": "b", "parent": 1}),
    ("set_parent", {"item": 3, "parent": 1}),
])
def test_reopening_over_capacity(refilled, do, fields):
    refilled("create", title="c")
    assert refilled(do, **fields) == FULL
    assert field(refilled, "state", 1) == "done"
    assert field(refilled, "parent", 3) is None
    assert refilled("create", title="d")["item"] == 4


def test_above_capacity_only_raising_is_refused(may):
    may("plan", item=2, sprint="may")
    may("close", item=1)
    may("plan", item=1, sprint=None)
    may("set_estimate", item=2, hours=10)
    may("create", title="c")
    assert may("plan", item=3, sprint="may") == OK
    assert may("plan", item=2, sprint="may") == OK
    assert may("set_estimate", item=2, hours=9)["ok"]


def test_bulk_plan_names_the_item_and_changes_nothing(may):
    may("plan", item=1, sprint=None)
    change = {"do": "plan", "sprint": "may"}
    assert may("bulk", items=[1, 2], change=change) == {**FULL, "item": 2}
    assert field(may, "sprint", 1) is None


def test_bulk_judges_each_item(may):
    may("set_estimate", item=2, hours=4)
    may("plan", item=2, sprint="may")
    change = {"do": "set_estimate", "hours": 5}
    assert may("bulk", items=[2, 1], change=change) == {**FULL, "item": 2}
    assert may("bulk", items=[1, 2], change=change) == OK


def test_protection(may):
    may("add_user", user="ann")
    may("protect", on=True)
    assert may("add_sprint", sprint="june", capacity=1) == refused(
        "not_allowed")
    assert may("plan", item=1, sprint=None) == refused("not_allowed")
    assert may("plan", item=1, sprint=None, by="ann") == OK
    assert may("sprint", sprint="may")["ok"]
