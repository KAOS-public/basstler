import pytest

from test_tracker import journal, refused, run
from tracker import Tracker


OK = {"ok": True}
FULL = refused("sprint_full")


@pytest.fixture
def team():
    """Sprint may (10 h); items 1 (4 h), 2 (6 h) and 3 (1 h), none planned."""
    tracker = Tracker()
    run(tracker, "add_sprint", sprint="may", capacity=10)
    for number, hours in ((1, 4), (2, 6), (3, 1)):
        run(tracker, "create", title="t")
        run(tracker, "set_estimate", item=number, hours=hours)
    return tracker


def plan(tracker, item, sprint="may"):
    return run(tracker, "plan", item=item, sprint=sprint)


def report(tracker, **fields):
    answer = run(tracker, "sprint", sprint="may", **fields)
    numbers = [item["item"] for item in answer["items"]]
    return numbers, answer["hours"], answer["progress"]


@pytest.mark.parametrize("sprint, capacity, code", [
    (" may ", 1, "exists"), ("may", -1, "bad_value"),
    ("june", 1.5, "bad_value"), ("june", None, "bad_value"),
    ("  ", 1, "bad_value"), ("x" * 13, 1, "bad_value")])
def test_add_sprint_refusals(team, sprint, capacity, code):
    answer = run(team, "add_sprint", sprint=sprint, capacity=capacity)
    assert answer == refused(code)


def test_plan_sets_shows_and_journals_the_sprint(team):
    assert run(team, "show", item=1)["sprint"] is None
    assert plan(team, 1, " may ") == OK
    assert run(team, "show", item=1)["sprint"] == "may"
    assert plan(team, 1, None) == OK
    assert [(entry["from"], entry["to"]) for entry in journal(team, 1)
            if entry["field"] == "sprint"] == [("may", None), (None, "may")]


def test_error_order_of_plan(team):
    assert plan(team, 9, "x" * 13) == refused("bad_value")
    assert plan(team, 9, "no") == refused("unknown_item")
    answer = run(team, "plan", item=1, sprint="no", by="eve")
    assert answer == refused("unknown_user")
    run(team, "close", item=1)
    run(team, "archive", item=1)
    assert plan(team, 1, "no") == refused("unknown_sprint")
    assert plan(team, 1) == refused("archived")


def test_sprint_reports_items_hours_and_progress(team):
    assert report(team) == ([], 0, 100)
    for number in (1, 2):
        plan(team, number)
    run(team, "set_priority", item=2, priority=5)
    run(team, "close", item=1)
    assert report(team) == ([2, 1], 6, 50)
    assert report(team, first=1) == ([2], 6, 50)
    run(team, "archive", item=1)
    assert report(team) == ([2], 6, 0)


def test_sprint_refusals(team):
    assert run(team, "sprint", sprint="no") == refused("unknown_sprint")
    answer = run(team, "sprint", sprint="no", first=0)
    assert answer == refused("bad_value")


def test_plan_and_set_estimate_stop_at_the_capacity(team):
    plan(team, 1)
    assert plan(team, 2) == OK
    assert plan(team, 3) == FULL
    assert run(team, "show", item=3)["sprint"] is None
    assert run(team, "set_estimate", item=1, hours=5) == FULL
    assert run(team, "set_estimate", item=1, hours=3)["ok"]
    assert plan(team, 3) == OK


@pytest.mark.parametrize("do, fields", [
    ("reopen", {"item": 1}),
    ("create", {"title": "part", "parent": 1}),
    ("set_parent", {"item": 3, "parent": 1})])
def test_hours_that_come_back_are_refused(team, do, fields):
    plan(team, 1)
    run(team, "close", item=1)
    plan(team, 2)
    run(team, "set_estimate", item=2, hours=7)
    assert run(team, do, **fields) == FULL
    assert run(team, "show", item=1)["state"] == "done"


def test_bulk_plan_is_checked_step_by_step(team):
    change = {"do": "plan", "sprint": "may"}
    answer = run(team, "bulk", items=[1, 2, 3], change=change)
    assert answer == {**FULL, "item": 3}
    assert report(team) == ([], 0, 100)
    answer = run(team, "bulk", items=[1], change={"do": "sprint"})
    assert answer == refused("bad_value")


def test_sprint_commands_under_protection(team):
    run(team, "add_user", user="gus")
    run(team, "set_role", user="gus", role="guest")
    run(team, "protect", on=True)
    for do, fields in (("add_sprint", {"sprint": "june", "capacity": 1}),
                       ("plan", {"item": 1, "sprint": "may"})):
        assert run(team, do, by="gus", **fields) == refused("not_allowed")
    assert report(team, by="gus") == ([], 0, 100)
