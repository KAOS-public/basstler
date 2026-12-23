import pytest

from helpers import refused, run


def add_sprint(tracker, sprint="may", capacity=10, **fields):
    return tracker.handle({"do": "add_sprint", "sprint": sprint,
                           "capacity": capacity, **fields})


def plan(tracker, item=1, sprint="may"):
    return run(tracker, "plan", item, sprint=sprint)


def show_sprint(tracker, sprint="may", **fields):
    return tracker.handle({"do": "sprint", "sprint": sprint, **fields})


def summary(tracker):
    answer = show_sprint(tracker)
    numbers = [item["item"] for item in answer["items"]]
    return numbers, answer["hours"], answer["progress"]


@pytest.fixture
def full(tracker):
    """Sprint may of 10 hours holds item 1 of 6 and item 2 of 4 hours.

    Item 3 takes 1 hour and is in no sprint.
    """
    add_sprint(tracker)
    for title in ("Two", "Three"):
        tracker.handle({"do": "create", "title": title})
    for number, hours in [(1, 6), (2, 4), (3, 1)]:
        run(tracker, "set_estimate", number, hours=hours)
    plan(tracker, 1)
    plan(tracker, 2)
    return tracker


def test_plan_sets_the_field_and_writes_the_journal(tracker):
    add_sprint(tracker)
    assert run(tracker, "show")["sprint"] is None
    assert plan(tracker, sprint=" may ") == {"ok": True}
    assert run(tracker, "show")["sprint"] == "may"
    assert plan(tracker, sprint=None) == {"ok": True}
    assert run(tracker, "journal")["entries"][0] == {
        "field": "sprint", "from": "may", "to": None, "by": None}


@pytest.mark.parametrize("name, capacity", [
    (" ", 1), ("x" * 13, 1), ("may", -1), ("may", 1.5),
    ("may", float("nan")), ("may", float("inf")),
])
def test_bad_sprint(tracker, name, capacity):
    assert add_sprint(tracker, name, capacity) == refused("bad_value")
    assert show_sprint(tracker) == refused("unknown_sprint")


def test_sprint_name_in_use(tracker):
    assert add_sprint(tracker, capacity=0) == {"ok": True}
    assert add_sprint(tracker, " may ") == refused("exists")
    assert add_sprint(tracker, capacity=-1) == refused("bad_value")
    assert add_sprint(tracker, "May") == {"ok": True}


def test_order_of_errors_of_plan(tracker):
    assert plan(tracker, 9) == refused("unknown_item")
    assert plan(tracker) == refused("unknown_sprint")
    run(tracker, "close")
    run(tracker, "archive")
    assert plan(tracker) == refused("unknown_sprint")
    assert plan(tracker, sprint=None) == refused("archived")


def test_empty_sprint(tracker):
    add_sprint(tracker)
    assert show_sprint(tracker) == {
        "ok": True, "items": [], "hours": 0, "progress": 100}


def test_done_and_archived_items(full):
    run(full, "close", 2)
    assert summary(full) == ([1, 2], 6, 50)
    run(full, "archive", 2)
    assert summary(full) == ([1], 6, 0)


def test_first_shortens_only_the_list(full):
    answer = show_sprint(full, first=1)
    assert len(answer["items"]) == 1
    assert answer["hours"] == 10
    assert show_sprint(full, first=0) == refused("bad_value")


@pytest.mark.parametrize("do, item, fields", [
    ("plan", 3, {"sprint": "may"}),
    ("set_estimate", 1, {"hours": 7}),
])
def test_full_sprint(full, do, item, fields):
    before = run(full, "show", item)
    assert run(full, do, item, **fields) == refused("sprint_full")
    assert run(full, "show", item) == before


def test_reopening_in_a_full_sprint(full):
    run(full, "close", 2)
    assert plan(full, 3) == {"ok": True}
    assert run(full, "reopen", 2) == refused("sprint_full")


@pytest.mark.parametrize("command", [
    {"do": "create", "title": "Part", "parent": 2},
    {"do": "set_parent", "item": 3, "parent": 2},
])
def test_opening_a_parent_in_a_full_sprint(full, command):
    run(full, "close", 2)
    plan(full, 3)
    assert full.handle(command) == refused("sprint_full")
    assert run(full, "show", 2)["state"] == "done"


def test_over_capacity_without_raising(full):
    run(full, "close", 2)
    plan(full, 3)
    assert run(full, "set_estimate", 2, hours=50) == {"ok": True, "before": 4}
    assert run(full, "set_estimate", 1, hours=6)["ok"]
    assert plan(full, 3, None) == {"ok": True}


def test_bulk_plan_is_all_or_nothing(full):
    add_sprint(full, "june", 6)
    answer = full.handle({"do": "bulk", "items": [3, 1],
                          "change": {"do": "plan", "sprint": "june"}})
    assert answer == {"ok": False, "error": "sprint_full", "item": 1}
    assert run(full, "show", 3)["sprint"] is None


def test_protection_covers_sprints(tracker):
    add_sprint(tracker)
    tracker.handle({"do": "protect", "on": True})
    assert add_sprint(tracker, "june") == refused("not_allowed")
    assert plan(tracker) == refused("not_allowed")
    assert show_sprint(tracker)["ok"]
