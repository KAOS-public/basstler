import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tracker import Tracker  # noqa: E402


def two_done_items():
    tracker = Tracker()
    for _ in range(2):
        tracker.answer({"do": "create", "title": "Paint"})
    tracker.answer({"do": "set_parent", "item": 2, "parent": 1})
    tracker.answer({"do": "close", "item": 2})
    tracker.answer({"do": "close", "item": 1})
    return tracker


def test_a_command_added_later_opens_done_items_with_open_parts():
    tracker = two_done_items()

    def undo(command):
        tracker.items[2]["state"] = "doing"
        return {}

    tracker.commands["undo"] = undo
    assert tracker.answer({"do": "undo"}) == {"ok": True}
    assert tracker.answer({"do": "show", "item": 1})["state"] == "open"
    assert tracker.answer({"do": "journal", "item": 1})["entries"][0] == {"field": "state", "from": "done", "to": "open", "by": None}


def test_a_whole_parent_written_as_a_float_is_kept_as_an_int():
    tracker = two_done_items()
    tracker.answer({"do": "create", "title": "Oil", "parent": 1.0})
    assert type(tracker.answer({"do": "show", "item": 3})["parent"]) is int


def test_a_command_added_later_cannot_change_an_archived_item_it_does_not_name():
    tracker = two_done_items()
    tracker.answer({"do": "archive", "item": 2})

    def rename_all(command):
        tracker.users["ann"] = "member"
        for item in tracker.items.values():
            item["title"] = "Oil"
        return {}

    tracker.commands["rename_all"] = rename_all
    assert tracker.answer({"do": "rename_all"}) == {"ok": False, "error": "archived"}
    assert [tracker.items[number]["title"] for number in (1, 2)] == ["Paint", "Paint"]
    assert tracker.users == {}


def test_a_command_added_later_cannot_overfill_a_sprint():
    tracker = Tracker()
    for command in ({"do": "create", "title": "Paint"}, {"do": "add_sprint", "sprint": "may", "capacity": 3},
                    {"do": "plan", "item": 1, "sprint": "may"}):
        tracker.answer(command)

    def double(command):
        tracker.items[1]["estimate"] = 4
        return {}

    tracker.commands["double"] = double
    assert tracker.answer({"do": "double"}) == {"ok": False, "error": "sprint_full"}
    assert tracker.answer({"do": "show", "item": 1})["estimate"] == 0


def test_too_much_work_comes_before_sprint_full():
    tracker = Tracker()
    for command in ({"do": "create", "title": "Paint"}, {"do": "add_user", "user": "ann"},
                    {"do": "set_limit", "user": "ann", "limit": 0}, {"do": "add_sprint", "sprint": "may", "capacity": 0},
                    {"do": "plan", "item": 1, "sprint": "may"}):
        tracker.answer(command)

    def rush(command):
        tracker.items[1].update(assignee="ann", state="doing", estimate=1)
        return {}

    tracker.commands["rush"] = rush
    assert tracker.answer({"do": "rush"}) == {"ok": False, "error": "too_much_work"}
