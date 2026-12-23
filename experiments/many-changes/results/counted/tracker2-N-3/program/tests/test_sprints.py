"""Requirement 16: sprints."""
import pytest

import commands

OK = {"ok": True}


def refused(code, **fields):
    return {"ok": False, "error": code, **fields}


@pytest.fixture
def may(run):
    """The sprint may with room for 10 hours, and items of 6, 4 and 3."""
    run("add_sprint", sprint="may", capacity=10)
    for number, hours in enumerate((6, 4, 3), start=1):
        run("create", title=f"item {number}")
        run("set_estimate", item=number, hours=hours)
    return run


def plan(run, number, sprint="may", **fields):
    return run("plan", item=number, sprint=sprint, **fields)


def totals(run, sprint="may"):
    answer = run("sprint", sprint=sprint)
    return answer["hours"], answer["progress"]


def numbers(run, **fields):
    answer = run("sprint", sprint="may", **fields)
    return [item["item"] for item in answer["items"]]


@pytest.mark.parametrize("capacity", [-1, 1.5, float("inf"), float("nan")])
def test_bad_capacity(may, capacity):
    answer = may("add_sprint", sprint="may", capacity=capacity)
    assert answer == refused("bad_value")


def test_names(may):
    assert may("add_sprint", sprint=" may ", capacity=1) == refused("exists")
    assert may("add_sprint", sprint=" ", capacity=1) == refused("bad_value")
    long_name = "x" * 13
    assert plan(may, 1, long_name) == refused("bad_value")
    assert may("sprint", sprint=long_name) == refused("bad_value")
    assert plan(may, 1, " may ") == OK
    assert may("show", item=1)["sprint"] == "may"


def test_plan_sets_and_clears_the_field(may):
    assert may("show", item=1)["sprint"] is None
    assert plan(may, 1) == OK
    assert plan(may, 1, None) == OK
    assert may("show", item=1)["sprint"] is None
    assert may("journal", item=1)["entries"][0] == {
        "field": "sprint", "from": "may", "to": None, "by": None}


def test_order_of_errors(may):
    assert plan(may, 9, "june") == refused("unknown_item")
    assert plan(may, 1, "june") == refused("unknown_sprint")
    assert plan(may, 1, "june", by="bob") == refused("unknown_user")
    assert may("sprint", sprint="june") == refused("unknown_sprint")
    assert may("sprint", sprint="june", by="bob") == refused("unknown_user")
    may("close", item=1)
    may("archive", item=1)
    assert plan(may, 1, "june") == refused("unknown_sprint")
    assert plan(may, 1) == refused("archived")


def test_sprint_answer(may):
    assert may("sprint", sprint="may") == {
        "ok": True, "items": [], "hours": 0, "progress": 100}
    plan(may, 1)
    plan(may, 2)
    may("set_priority", item=2, priority=5)
    may("close", item=1)
    assert numbers(may) == [2, 1]
    assert numbers(may, first=1) == [2]
    assert totals(may) == (4, 50)
    assert may("sprint", sprint="may", first=0) == refused("bad_value")
    may("archive", item=1)
    assert numbers(may) == [2]
    assert totals(may) == (4, 0)


def test_planning_up_to_the_capacity(may):
    assert plan(may, 1) == OK
    assert plan(may, 2) == OK
    assert plan(may, 3) == refused("sprint_full")
    assert may("show", item=3)["sprint"] is None
    assert totals(may) == (10, 0)


def test_estimate_and_reopen_cannot_overfill(may):
    plan(may, 1)
    plan(may, 2)
    assert may("set_estimate", item=1, hours=7) == refused("sprint_full")
    may("close", item=1)
    assert plan(may, 3) == OK
    assert may("reopen", item=1) == refused("sprint_full")
    assert may("show", item=1)["state"] == "done"


def test_reopening_by_a_part_cannot_overfill(may):
    plan(may, 1)
    may("close", item=1)
    plan(may, 2)
    plan(may, 3)
    assert may("set_parent", item=2, parent=1) == refused("sprint_full")


def test_overfull_sprint_allows_what_does_not_raise(may, monkeypatch):
    plan(may, 1)
    plan(may, 2)

    def swap(items, command):
        items.peek(1).estimate, items.peek(2).estimate = 3, 7
        return {}

    monkeypatch.setitem(commands.HANDLERS, "made_up", swap)
    assert may("made_up") == OK


def test_too_much_work_comes_first(may, monkeypatch):
    may("add_user", user="ann")
    may("set_limit", user="ann", limit=0)
    may("assign", item=1, user="ann")
    plan(may, 1)
    plan(may, 2)

    def start_and_raise(items, command):
        items.peek(1).state, items.peek(1).estimate = "doing", 20
        return {}

    monkeypatch.setitem(commands.HANDLERS, "made_up", start_and_raise)
    assert may("made_up") == refused("too_much_work")


def test_bulk_is_all_or_nothing(may):
    answer = may("bulk", items=[1, 2, 3],
                 change={"do": "plan", "sprint": "may"})
    assert answer == refused("sprint_full", item=3)
    assert numbers(may) == []


def test_protection(may):
    may("protect", on=True)
    assert plan(may, 1) == refused("not_allowed")
    answer = may("add_sprint", sprint="june", capacity=1)
    assert answer == refused("not_allowed")
    assert may("sprint", sprint="may")["ok"]


def test_refused_add_sprint_adds_nothing(may):
    answer = may("add_sprint", sprint="june", capacity=1, by="bob")
    assert answer == refused("unknown_user")
    assert may("sprint", sprint="june") == refused("unknown_sprint")
