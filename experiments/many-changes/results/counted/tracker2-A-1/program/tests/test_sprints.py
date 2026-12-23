import pytest

from test_bulk import OK
from test_items import change, refused
from tracker import Tracker


@pytest.fixture
def sprint(send):
    """A program with the sprint may, holding 10 hours, and three items.

    Items 1 and 2 have 6 hours each and item 1 is planned for may.
    """
    send("add_sprint", sprint="may", capacity=10)
    for number, hours in enumerate([6, 6, 0], start=1):
        send("create", title=f"T{number}")
        send("set_estimate", item=number, hours=hours)
    send("plan", item=1, sprint="may")
    return send


def summary(send, name="may", **fields):
    answer = send("sprint", sprint=name, **fields)
    numbers = [item["item"] for item in answer["items"]]
    return numbers, answer["hours"], answer["progress"]


def assert_full(send, do, **fields):
    """The command is refused with sprint_full and changes nothing."""
    before = everything(send)
    assert send(do, **fields) == refused("sprint_full")
    assert everything(send) == before


def everything(send):
    return [
        (send("show", item=n), send("journal", item=n)) for n in (1, 2, 3)
    ], send("sprint", sprint="may")


@pytest.mark.parametrize(
    "fields, error",
    [
        ({"capacity": 1}, "bad_value"),
        ({"sprint": " ", "capacity": 1}, "bad_value"),
        ({"sprint": "june"}, "bad_value"),
        ({"sprint": "june", "capacity": -1}, "bad_value"),
        ({"sprint": "june", "capacity": 1.0}, "bad_value"),
        ({"sprint": "june", "capacity": True}, "bad_value"),
        ({"sprint": "june", "capacity": None}, "bad_value"),
        ({"sprint": "may", "capacity": -1}, "bad_value"),
        ({"sprint": " may ", "capacity": 1}, "exists"),
    ],
)
def test_add_sprint_refuses(sprint, fields, error):
    assert sprint("add_sprint", **fields) == refused(error)


def test_an_empty_sprint_of_capacity_0(send):
    assert send("add_sprint", sprint="june", capacity=0) == OK
    assert send("sprint", sprint=" june ") == {
        "ok": True, "items": [], "hours": 0, "progress": 100,
    }


def test_plan_sets_the_field_and_null_clears_it(sprint):
    assert sprint("show", item=1)["sprint"] == "may"
    assert sprint("plan", item=1, sprint=None) == OK
    assert sprint("show", item=1)["sprint"] is None
    assert sprint("journal", item=1)["entries"][0] == change("sprint", "may", None)


@pytest.mark.parametrize(
    "do, fields, error",
    [
        ("plan", {"item": 1}, "bad_value"),
        ("plan", {"item": 9, "sprint": ""}, "bad_value"),
        ("plan", {"item": 9, "sprint": "june"}, "unknown_item"),
        ("plan", {"item": 1, "sprint": "june"}, "unknown_sprint"),
        ("sprint", {}, "bad_value"),
        ("sprint", {"sprint": None}, "bad_value"),
        ("sprint", {"sprint": "june"}, "unknown_sprint"),
        ("sprint", {"sprint": "june", "first": 0}, "bad_value"),
    ],
)
def test_plan_and_sprint_refuse(sprint, do, fields, error):
    assert sprint(do, **fields) == refused(error)


def test_unknown_sprint_comes_before_archived(sprint):
    sprint("close", item=1)
    sprint("archive", item=1)
    assert sprint("plan", item=1, sprint="june") == refused("unknown_sprint")
    assert sprint("plan", item=1, sprint=None) == refused("archived")


def test_the_sprint_lists_its_items_with_hours_and_progress(sprint):
    sprint("plan", item=3, sprint="may")
    sprint("set_priority", item=3, priority=5)
    assert summary(sprint) == ([3, 1], 6, 0)
    assert summary(sprint, first=1) == ([3], 6, 0)
    sprint("close", item=1)
    assert summary(sprint) == ([3, 1], 0, 50)
    sprint("archive", item=1)
    assert summary(sprint) == ([3], 0, 0)


def test_planning_over_the_capacity_is_refused(sprint):
    assert_full(sprint, "plan", item=2, sprint="may")


def test_the_capacity_may_be_reached(sprint):
    sprint("set_estimate", item=2, hours=4)
    assert sprint("plan", item=2, sprint="may") == OK
    assert summary(sprint) == ([1, 2], 10, 0)


def test_a_higher_estimate_over_the_capacity_is_refused(sprint):
    assert_full(sprint, "set_estimate", item=1, hours=11)


def test_reopening_over_the_capacity_is_refused(sprint):
    sprint("close", item=1)
    assert sprint("plan", item=2, sprint="may") == OK
    assert_full(sprint, "reopen", item=1)


@pytest.mark.parametrize(
    "do, fields",
    [("create", {"title": "P", "parent": 1}), ("set_parent", {"item": 3, "parent": 1})],
)
def test_opening_a_whole_over_the_capacity_is_refused(sprint, do, fields):
    sprint("close", item=1)
    sprint("plan", item=2, sprint="may")
    assert_full(sprint, do, **fields)


def test_bulk_takes_all_back_when_the_sprint_is_full(sprint):
    before = everything(sprint)
    answer = sprint(
        "bulk", items=[3, 2], change={"do": "plan", "sprint": "may"}
    )
    assert answer == {**refused("sprint_full"), "item": 2}
    assert everything(sprint) == before


def tracker_with_later_command():
    """A tracker whose command `later` overfills a sprint and starts its item.

    The item is of ann, who may be doing nothing.
    """
    tracker = Tracker()

    def later(command):
        for item in tracker._items.values():
            item.update(sprint="may", estimate=2, state=command["state"])
        return {}

    tracker._commands["later"] = later
    for command in [
        {"do": "add_sprint", "sprint": "may", "capacity": 1},
        {"do": "add_user", "user": "ann"},
        {"do": "set_limit", "user": "ann", "limit": 0},
        {"do": "create", "title": "A"},
        {"do": "assign", "item": 1, "user": "ann"},
    ]:
        tracker.execute(command)
    return tracker


@pytest.mark.parametrize(
    "state, error", [("open", "sprint_full"), ("doing", "too_much_work")]
)
def test_commands_added_later_are_held_to_the_capacity(state, error):
    tracker = tracker_with_later_command()
    assert tracker.execute({"do": "later", "state": state}) == refused(error)
    assert tracker.execute({"do": "show", "item": 1})["sprint"] is None
