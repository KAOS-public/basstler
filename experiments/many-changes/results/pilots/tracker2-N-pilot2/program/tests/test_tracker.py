import pytest

from helpers import refused
from tracker import Tracker


def on_item(tracker, do, number=1):
    return tracker.handle({"do": do, "item": number})


def listed(tracker):
    return tracker.handle({"do": "list"})


def test_create_numbers_items_and_trims_titles(tracker):
    answer = tracker.handle({"do": "create", "title": " \t Oil hinge \n"})
    assert answer == {"ok": True, "item": 2}
    assert on_item(tracker, "show", 2) == {
        "ok": True, "item": 2, "title": "Oil hinge", "state": "open",
        "priority": 3, "labels": [], "assignee": None, "blocked_by": [],
            "parent": None, "archived": False, "estimate": 0,
            "sprint": None}


@pytest.mark.parametrize("title", ["", "  \t "])
def test_empty_title_is_refused_and_uses_no_number(tracker, title):
    assert tracker.handle({"do": "create", "title": title}) == refused("bad_value")
    answer = tracker.handle({"do": "create", "title": "Next"})
    assert answer == {"ok": True, "item": 2}


def test_close_and_reopen(tracker):
    assert on_item(tracker, "close") == {"ok": True}
    assert on_item(tracker, "show")["state"] == "done"
    assert on_item(tracker, "reopen") == {"ok": True}
    assert on_item(tracker, "show")["state"] == "open"


def test_close_done_item_is_refused(tracker):
    on_item(tracker, "close")
    assert on_item(tracker, "close") == refused("wrong_state")
    assert on_item(tracker, "show")["state"] == "done"


def test_reopen_open_item_is_refused(tracker):
    assert on_item(tracker, "reopen") == refused("wrong_state")
    assert on_item(tracker, "show")["state"] == "open"


@pytest.mark.parametrize("do", ["show", "start", "close", "reopen"])
@pytest.mark.parametrize("number", [0, 2, -1])
def test_unknown_item(tracker, do, number):
    assert on_item(tracker, do, number) == refused("unknown_item")


def test_unknown_command_comes_first(tracker):
    command = {"do": "delete", "item": 9, "title": ""}
    assert tracker.handle(command) == refused("unknown_command")


def test_list_is_empty_at_start():
    assert listed(Tracker()) == {"ok": True, "items": []}


def test_list_shows_all_items(tracker):
    tracker.handle({"do": "create", "title": "Oil hinge"})
    on_item(tracker, "close")
    assert listed(tracker) == {"ok": True, "items": [
        {"item": 1, "title": "Paint the door", "state": "done", "priority": 3},
        {"item": 2, "title": "Oil hinge", "state": "open", "priority": 3},
    ]}


def test_changing_an_answer_changes_no_item(tracker):
    on_item(tracker, "show")["title"] = "changed"
    listed(tracker)["items"][0]["title"] = "changed"
    assert on_item(tracker, "show")["title"] == "Paint the door"


def test_start_changes_open_to_doing(tracker):
    assert on_item(tracker, "start") == {"ok": True}
    assert on_item(tracker, "show")["state"] == "doing"


@pytest.mark.parametrize("before", [["start"], ["close"]])
def test_start_is_refused_unless_open(tracker, before):
    for do in before:
        on_item(tracker, do)
    state = on_item(tracker, "show")["state"]
    assert on_item(tracker, "start") == refused("wrong_state")
    assert on_item(tracker, "show")["state"] == state


def test_close_works_from_doing(tracker):
    on_item(tracker, "start")
    assert on_item(tracker, "close") == {"ok": True}
    assert on_item(tracker, "show")["state"] == "done"


def test_reopen_doing_item_is_refused(tracker):
    on_item(tracker, "start")
    assert on_item(tracker, "reopen") == refused("wrong_state")
    assert on_item(tracker, "show")["state"] == "doing"


@pytest.fixture
def mixed(tracker):
    """Items 1 to 4 in the states open, doing, done, open."""
    for title in ["Two", "Three", "Four"]:
        tracker.handle({"do": "create", "title": title})
    on_item(tracker, "start", 2)
    on_item(tracker, "close", 3)
    return tracker


def numbers(tracker, **fields):
    answer = tracker.handle({"do": "list", **fields})
    return [item["item"] for item in answer["items"]]


@pytest.mark.parametrize("fields, expected", [
    ({"state": "open"}, [1, 4]),
    ({"state": "doing"}, [2]),
    ({"state": "done"}, [3]),
    ({"first": 1}, [1]),
    ({"first": 2.0}, [1, 2]),
    ({"first": 99}, [1, 2, 3, 4]),
    ({"state": "open", "first": 1}, [1]),
])
def test_list_filtered_and_shortened(mixed, fields, expected):
    assert numbers(mixed, **fields) == expected


@pytest.mark.parametrize("fields", [
    {"state": "closed"}, {"state": ""}, {"first": 0}, {"first": -1},
    {"first": 1.5}, {"first": float("inf")},
])
def test_list_bad_value(tracker, fields):
    assert tracker.handle({"do": "list", **fields}) == refused("bad_value")


def set_priority(tracker, priority, number=1):
    return tracker.handle(
        {"do": "set_priority", "item": number, "priority": priority})


def test_set_priority_answers_with_the_priority_before(tracker):
    assert set_priority(tracker, 1) == {"ok": True, "before": 3}
    assert set_priority(tracker, 5) == {"ok": True, "before": 1}
    assert set_priority(tracker, 5) == {"ok": True, "before": 5}
    assert on_item(tracker, "show")["priority"] == 5


def test_whole_float_priority_is_stored_as_integer(tracker):
    set_priority(tracker, 2.0)
    priority = on_item(tracker, "show")["priority"]
    assert priority == 2 and isinstance(priority, int)


@pytest.mark.parametrize("priority", [
    0, 6, -1, 2.5, float("inf"), float("nan")])
@pytest.mark.parametrize("number", [1, 9])
def test_bad_priority_changes_nothing(tracker, priority, number):
    assert set_priority(tracker, priority, number) == refused("bad_value")
    assert on_item(tracker, "show")["priority"] == 3


def test_set_priority_of_unknown_item(tracker):
    assert set_priority(tracker, 2, 9) == refused("unknown_item")


@pytest.mark.parametrize("fields, expected", [
    ({}, [2, 1, 4, 3]),
    ({"first": 2}, [2, 1]),
    ({"state": "open"}, [1, 4]),
    ({"state": "open", "first": 1}, [1]),
])
def test_list_is_sorted_by_priority_then_number(mixed, fields, expected):
    set_priority(mixed, 1, 3)
    set_priority(mixed, 5, 2)
    assert numbers(mixed, **fields) == expected


def test_shortening_happens_after_sorting(mixed):
    set_priority(mixed, 4, 4)
    assert numbers(mixed, state="open", first=1) == [4]
