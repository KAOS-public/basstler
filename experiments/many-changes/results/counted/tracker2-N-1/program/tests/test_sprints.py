import pytest

from conftest import OK, refused


@pytest.fixture
def may(run):
    """A sprint with room for 5 hours; items 1, 2 and 3 take 3, 2 and 4."""
    run("add_sprint", sprint="may", capacity=5)
    for number, hours in enumerate([3, 2, 4], start=1):
        run("create", title="Paint")
        run("set_estimate", item=number, hours=hours)
    return run


def sprint(run, name="may", **fields):
    answer = run("sprint", sprint=name, **fields)
    assert answer.pop("ok")
    answer["items"] = [item["item"] for item in answer["items"]]
    return answer


@pytest.mark.parametrize("name, capacity", [
    (" ", 1), ("x" * 13, 1), ("may", -1), ("may", 1.5), ("june", float("nan")),
])
def test_bad_sprint(may, name, capacity):
    answer = may("add_sprint", sprint=name, capacity=capacity)
    assert answer == refused("bad_value")


def test_sprint_name_in_use(may):
    assert may("add_sprint", sprint=" may ", capacity=1) == refused("exists")
    assert may("add_sprint", sprint="May", capacity=0) == OK


def test_plan_sets_and_clears_the_field(may):
    assert may("show", item=1)["sprint"] is None
    assert may("plan", item=1, sprint=" may ") == OK
    assert may("show", item=1)["sprint"] == "may"
    assert may("plan", item=1, sprint=None) == OK
    assert may("show", item=1)["sprint"] is None
    assert len(may("journal", item=1)["entries"]) == 3


def test_unknown_sprint(may):
    assert may("sprint", sprint="june") == refused("unknown_sprint")
    assert may("plan", item=1, sprint="june") == refused("unknown_sprint")
    assert may("plan", item=9, sprint="june") == refused("unknown_item")
    may("close", item=1)
    may("archive", item=1)
    assert may("plan", item=1, sprint="june") == refused("unknown_sprint")
    assert may("plan", item=1, sprint="may") == refused("archived")


def test_sprint_answer(may):
    assert sprint(may) == {"items": [], "hours": 0, "progress": 100}
    may("set_estimate", item=3, hours=0)
    for number in (1, 2, 3):
        may("plan", item=number, sprint="may")
    may("set_priority", item=3, priority=5)
    may("close", item=1)
    assert sprint(may) == {"items": [3, 1, 2], "hours": 2, "progress": 33}
    assert sprint(may, first=1) == {"items": [3], "hours": 2, "progress": 33}
    may("archive", item=1)
    assert sprint(may) == {"items": [3, 2], "hours": 2, "progress": 0}


def test_plan_beyond_capacity(may):
    assert may("plan", item=1, sprint="may") == OK
    assert may("plan", item=2, sprint="may") == OK
    assert may("plan", item=3, sprint="may") == refused("sprint_full")
    assert may("show", item=3)["sprint"] is None


def test_only_a_rise_above_capacity_is_refused(may):
    may("plan", item=1, sprint="may")
    may("close", item=1)
    may("plan", item=3, sprint="may")
    assert may("reopen", item=1) == refused("sprint_full")
    assert may("set_estimate", item=3, hours=6)["error"] == "sprint_full"
    assert may("set_estimate", item=1, hours=9)["ok"]
    assert may("set_estimate", item=3, hours=5)["ok"]


def test_commands_added_later_cannot_overfill_a_sprint(may, add_command):
    may("plan", item=1, sprint="may")
    may("close", item=1)
    may("plan", item=3, sprint="may")
    may("set_estimate", item=3, hours=5)
    add_command("undo", lambda item: setattr(item, "state", "open"))
    assert may("undo") == refused("sprint_full")


def test_reopening_by_a_new_part_can_fill_a_sprint(may):
    may("plan", item=1, sprint="may")
    may("close", item=1)
    may("plan", item=3, sprint="may")
    assert may("set_parent", item=2, parent=1)["error"] == "sprint_full"


def test_too_much_work_comes_first(may, add_command):
    may("add_user", user="ann")
    may("set_limit", user="ann", limit=0)
    may("assign", item=3, user="ann")

    def start_and_plan(item):
        if item.item == 3:
            item.state, item.sprint = "doing", "may"

    add_command("both", start_and_plan)
    assert may("both") == refused("too_much_work")


def test_bulk_plan_is_all_or_nothing(may):
    change = {"do": "plan", "sprint": "may"}
    answer = may("bulk", items=[1, 3], change=change)
    assert answer == {"ok": False, "error": "sprint_full", "item": 3}
    assert sprint(may)["items"] == []
    assert may("bulk", items=[1, 2], change=change) == OK


def test_protection(may):
    may("protect", on=True)
    assert may("plan", item=1, sprint="may") == refused("not_allowed")
    assert sprint(may)["items"] == []
