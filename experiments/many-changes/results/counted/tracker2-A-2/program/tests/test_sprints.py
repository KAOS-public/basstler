import pytest

from test_items import refused
from tracker import Tracker


def do(tracker, name, **values):
    return tracker.handle({"do": name, **values})


def plan(tracker, item, sprint="may", **values):
    return do(tracker, "plan", item=item, sprint=sprint, **values)


def sprint(tracker, name="may", **values):
    return do(tracker, "sprint", sprint=name, **values)


def show(tracker, item):
    return do(tracker, "show", item=item)


@pytest.fixture
def may():
    """Items 1 to 3 take 4, 5 and 6 hours; `may` has room for 10."""
    tracker = Tracker()
    for number, hours in enumerate((4, 5, 6), 1):
        do(tracker, "create", title="x")
        do(tracker, "set_estimate", item=number, hours=hours)
    assert do(tracker, "add_sprint", sprint="may", capacity=10) == {"ok": True}
    return tracker


@pytest.mark.parametrize("values", [
    {"sprint": "june"}, {"capacity": 1}, {"sprint": " ", "capacity": 1},
    {"sprint": "june", "capacity": -1}, {"sprint": "june", "capacity": 1.0},
    {"sprint": "june", "capacity": True}, {"sprint": "june", "capacity": None},
    {"sprint": "may", "capacity": -1},
])
def test_add_sprint_bad_value(may, values):
    assert do(may, "add_sprint", **values) == refused("bad_value")


def test_sprint_name_in_use(may):
    answer = do(may, "add_sprint", sprint=" may ", capacity=99)
    assert answer == refused("exists")


def test_plan_sets_and_clears_the_field_and_is_journaled(may):
    assert show(may, 1)["sprint"] is None
    assert plan(may, 1, " may ", by="ann") == {"ok": True}
    assert show(may, 1)["sprint"] == "may"
    assert plan(may, 1, None) == {"ok": True}
    assert show(may, 1)["sprint"] is None
    assert do(may, "journal", item=1, first=2)["entries"][1] == {
        "field": "sprint", "from": None, "to": "may", "by": "ann"}


@pytest.mark.parametrize("values, code", [
    ({"item": 1}, "bad_value"),
    ({"item": 9, "sprint": ""}, "bad_value"),
    ({"item": 9, "sprint": "june"}, "unknown_item"),
    ({"item": 1, "sprint": "june"}, "unknown_sprint"),
])
def test_plan_refused(may, values, code):
    assert do(may, "plan", **values) == refused(code)


@pytest.mark.parametrize("name, code", [
    ("june", "unknown_sprint"), ("may", "archived")])
def test_plan_archived_item(may, name, code):
    do(may, "close", item=1)
    do(may, "archive", item=1)
    assert plan(may, 1, name) == refused(code)


def test_sprint_answers_items_hours_and_progress(may):
    empty = {"ok": True, "items": [], "hours": 0, "progress": 100}
    assert sprint(may) == empty
    plan(may, 1)
    plan(may, 2)
    do(may, "set_priority", item=2, priority=5)
    answer = sprint(may)
    assert [item["item"] for item in answer["items"]] == [2, 1]
    assert (answer["hours"], answer["progress"]) == (9, 0)
    do(may, "close", item=1)
    answer = sprint(may, first=1)
    assert [item["item"] for item in answer["items"]] == [2]
    assert (answer["hours"], answer["progress"]) == (5, 50)


def test_sprint_leaves_out_archived_items(may):
    plan(may, 1)
    do(may, "close", item=1)
    do(may, "archive", item=1)
    assert sprint(may) == {"ok": True, "items": [], "hours": 0,
                           "progress": 100}


@pytest.mark.parametrize("values, code", [
    ({}, "bad_value"), ({"sprint": None}, "bad_value"),
    ({"sprint": "may", "first": 0}, "bad_value"),
    ({"sprint": "june"}, "unknown_sprint"),
])
def test_sprint_refused(may, values, code):
    assert do(may, "sprint", **values) == refused(code)


def test_plan_above_capacity_changes_nothing(may):
    plan(may, 3)
    journal = do(may, "journal", item=2)
    assert plan(may, 2) == refused("sprint_full")
    assert show(may, 2)["sprint"] is None
    assert do(may, "journal", item=2) == journal


def test_sprint_may_be_filled_exactly(may):
    plan(may, 1)
    assert plan(may, 3) == {"ok": True}


def test_raising_an_estimate_above_capacity(may):
    plan(may, 1)
    answer = do(may, "set_estimate", item=1, hours=11)
    assert answer == refused("sprint_full")
    assert show(may, 1)["estimate"] == 4


@pytest.fixture
def overfull(may):
    """`may` holds item 3 and the done item 2, whose hours do not count."""
    do(may, "close", item=2)
    plan(may, 2)
    plan(may, 3)
    return may


def test_reopening_above_capacity(overfull):
    assert do(overfull, "reopen", item=2) == refused("sprint_full")
    assert show(overfull, 2)["state"] == "done"


def test_opening_a_done_whole_above_capacity(overfull):
    answer = do(overfull, "create", title="part", parent=2)
    assert answer == refused("sprint_full")
    assert show(overfull, 4) == refused("unknown_item")


def test_full_sprint_allows_what_does_not_raise_the_sum(may):
    plan(may, 3)

    def shrink(command):
        may._sprints["may"] = 0
        return {}

    may._commands["shrink"] = shrink
    assert do(may, "shrink") == {"ok": True}
    assert do(may, "set_estimate", item=3, hours=5)["ok"]
    assert plan(may, 3) == {"ok": True}
    assert plan(may, 3, None) == {"ok": True}


def test_later_command_cannot_overfill(may):
    def cram(command):
        for number in (1, 2, 3):
            may._find({"item": number}).sprint = "may"
        return {}

    may._commands["cram"] = cram
    assert do(may, "cram") == refused("sprint_full")
    assert sprint(may)["items"] == []


def test_too_much_work_comes_first(may):
    do(may, "add_user", user="ann")
    do(may, "set_limit", user="ann", limit=0)
    do(may, "assign", item=1, user="ann")

    def cram(command):
        item = may._find(command)
        item.state, item.estimate, item.sprint = "doing", 11, "may"
        return {}

    may._commands["cram"] = cram
    assert do(may, "cram", item=1) == refused("too_much_work")


def test_bulk_plan_is_all_or_nothing(may):
    change = {"do": "plan", "sprint": "may"}
    answer = do(may, "bulk", items=[1, 2, 3], change=change)
    assert answer == {"ok": False, "error": "sprint_full", "item": 3}
    assert sprint(may)["items"] == []


@pytest.mark.parametrize("change", [
    {"do": "sprint", "sprint": "may"},
    {"do": "add_sprint", "sprint": "june", "capacity": 1},
])
def test_bulk_does_not_take_commands_without_item(may, change):
    assert do(may, "bulk", items=[1], change=change) == refused("bad_value")


def test_protection(may):
    do(may, "add_user", user="gus")
    do(may, "set_role", user="gus", role="guest")
    do(may, "protect", on=True)
    add = do(may, "add_sprint", sprint="june", capacity=1, by="gus")
    assert add == refused("not_allowed")
    assert plan(may, 1, by="gus") == refused("not_allowed")
    assert sprint(may)["ok"]
