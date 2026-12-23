import pytest
from test_bulk import show
from test_items import entry, refused
from test_protection import give

from tracker import Item, Tracker


def plan(tracker, item, sprint="may"):
    return give(tracker, "plan", item=item, sprint=sprint)


def sprint(tracker, name="may", **fields):
    return give(tracker, "sprint", sprint=name, **fields)


def add(tracker, name="may", capacity=10):
    return give(tracker, "add_sprint", sprint=name, capacity=capacity)


def numbers(answer):
    return [item["item"] for item in answer["items"]]


def summed(tracker):
    answer = sprint(tracker)
    return numbers(answer), answer["hours"], answer["progress"]


@pytest.fixture
def tracker():
    """Sprint may with room for 10; items 1 to 3 of 4, 6 and 1 hours."""
    tracker = Tracker()
    assert add(tracker) == {"ok": True}
    for number, hours in enumerate((4, 6, 1), start=1):
        give(tracker, "create", title="A")
        give(tracker, "set_estimate", item=number, hours=hours)
    return tracker


@pytest.mark.parametrize("name, capacity, code", [
    ("june", -1, "bad_value"), ("june", 1.0, "bad_value"),
    ("june", True, "bad_value"), ("june", None, "bad_value"),
    (None, 1, "bad_value"), (7, 1, "bad_value"),
    ("may", -1, "bad_value"), ("may", 1, "exists")])
def test_add_sprint_refusals(tracker, name, capacity, code):
    assert add(tracker, name, capacity) == refused(code)


def test_capacity_of_zero(tracker):
    assert add(tracker, "june", 0) == {"ok": True}
    assert plan(tracker, 3, "june") == refused("sprint_full")


def test_plan_is_shown_and_journaled(tracker):
    assert show(tracker, 1)["sprint"] is None
    assert plan(tracker, 1) == {"ok": True}
    assert show(tracker, 1)["sprint"] == "may"
    assert plan(tracker, 1, None) == {"ok": True}
    newest = give(tracker, "journal", item=1)["entries"][:2]
    assert newest == [entry("sprint", "may", None),
                      entry("sprint", None, "may")]


@pytest.mark.parametrize("item, name, code", [
    (9, 7, "bad_value"), (9, "june", "unknown_item"),
    (1, "june", "unknown_sprint")])
def test_plan_refusals(tracker, item, name, code):
    assert plan(tracker, item, name) == refused(code)


def test_unknown_sprint_comes_before_archived(tracker):
    give(tracker, "close", item=1)
    give(tracker, "archive", item=1)
    assert plan(tracker, 1, "june") == refused("unknown_sprint")
    assert plan(tracker, 1) == refused("archived")


@pytest.mark.parametrize("name, code", [
    ("june", "unknown_sprint"), (None, "bad_value"), (1, "bad_value")])
def test_sprint_refusals(tracker, name, code):
    assert sprint(tracker, name) == refused(code)


def test_empty_sprint(tracker):
    assert sprint(tracker) == {"ok": True, "items": [], "hours": 0,
                               "progress": 100}


def test_sprint_answers_items_hours_and_progress(tracker):
    plan(tracker, 1)
    plan(tracker, 3)
    give(tracker, "set_priority", item=3, priority=5)
    assert summed(tracker) == ([3, 1], 5, 0)
    give(tracker, "close", item=1)
    assert summed(tracker) == ([3, 1], 1, 50)
    assert numbers(sprint(tracker, first=1)) == [3]
    assert sprint(tracker, first=1)["hours"] == 1
    give(tracker, "archive", item=1)
    assert summed(tracker) == ([3], 1, 0)


def test_full_sprint(tracker):
    assert plan(tracker, 1) == {"ok": True}
    assert plan(tracker, 2) == {"ok": True}
    assert plan(tracker, 3) == refused("sprint_full")
    assert show(tracker, 3)["sprint"] is None
    answer = give(tracker, "set_estimate", item=1, hours=5)
    assert answer == refused("sprint_full")
    assert show(tracker, 1)["estimate"] == 4


def test_reopening_cannot_overfill(tracker):
    plan(tracker, 2)
    give(tracker, "close", item=2)
    plan(tracker, 1)
    give(tracker, "set_estimate", item=1, hours=10)
    assert give(tracker, "reopen", item=2) == refused("sprint_full")
    answer = give(tracker, "create", title="P", parent=2)
    assert answer == refused("sprint_full")
    assert show(tracker, 2)["state"] == "done"


def test_bulk_takes_all_back(tracker):
    answer = give(tracker, "bulk", items=[1, 2, 3],
                  change={"do": "plan", "sprint": "may"})
    assert answer == {**refused("sprint_full"), "item": 3}
    assert summed(tracker) == ([], 0, 100)


def test_later_commands_keep_the_capacity(tracker):
    def create_planned(command):
        tracker._items[4] = Item(4, "N", estimate=11, sprint="may")
        return {}

    tracker._commands["create_planned"] = create_planned
    assert give(tracker, "create_planned") == refused("sprint_full")
    assert show(tracker, 4) == refused("unknown_item")


def test_overfull_sprint_may_stay_or_fall(tracker):
    """Stands for a later command that lowers a capacity."""
    plan(tracker, 1)
    plan(tracker, 2)
    tracker._sprints["may"] = 0
    assert give(tracker, "edit", item=1, title="B") == {"ok": True}
    assert give(tracker, "set_estimate", item=1, hours=3)["ok"]
    answer = give(tracker, "set_estimate", item=1, hours=4)
    assert answer == refused("sprint_full")


def test_too_much_work_comes_before_sprint_full(tracker):
    def both(command):
        tracker._items[1].state = "doing"
        tracker._items[1].sprint = "may"
        tracker._items[1].estimate = 11
        return {}

    tracker._commands["both"] = both
    give(tracker, "add_user", user="ann")
    give(tracker, "assign", item=1, user="ann")
    give(tracker, "set_limit", user="ann", limit=0)
    assert give(tracker, "both") == refused("too_much_work")


def test_protection(tracker):
    give(tracker, "add_user", user="ann")
    give(tracker, "protect", on=True, by="ann")
    assert plan(tracker, 1) == refused("not_allowed")
    assert add(tracker, "june") == refused("not_allowed")
    assert sprint(tracker)["ok"]
