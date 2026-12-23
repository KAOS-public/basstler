import pytest

from commands import execute
from items import Items


@pytest.fixture
def run():
    items = Items()
    return lambda do, **fields: execute(items, {"do": do, **fields})


def refused(code):
    return {"ok": False, "error": code}


def test_create_numbers_items_from_one(run):
    assert run("create", title="a") == {"ok": True, "item": 1}
    assert run("create", title="b") == {"ok": True, "item": 2}


def test_show_gives_all_fields_with_trimmed_title(run):
    run("create", title=" \t Paint the door \n")
    assert run("show", item=1) == {
        "ok": True, "item": 1, "title": "Paint the door", "state": "open",
        "priority": 3, "labels": [], "assignee": None, "blocked_by": [],
        "parent": None, "archived": False, "estimate": 0, "sprint": None}


@pytest.mark.parametrize("title", ["", "  \t "])
def test_empty_title_is_refused_and_uses_no_number(run, title):
    assert run("create", title=title) == refused("bad_value")
    assert run("list") == {"ok": True, "items": []}
    assert run("create", title="a") == {"ok": True, "item": 1}


def test_close_and_reopen(run):
    run("create", title="a")
    assert run("close", item=1) == {"ok": True}
    assert run("show", item=1)["state"] == "done"
    assert run("reopen", item=1) == {"ok": True}
    assert run("show", item=1)["state"] == "open"


def test_wrong_state_changes_nothing(run):
    run("create", title="a")
    assert run("reopen", item=1) == refused("wrong_state")
    assert run("show", item=1)["state"] == "open"
    run("close", item=1)
    assert run("close", item=1) == refused("wrong_state")
    assert run("show", item=1)["state"] == "done"


def test_list_gives_all_items(run):
    run("create", title="a")
    run("create", title="b")
    run("close", item=2)
    assert run("list") == {"ok": True, "items": [
        {"item": 1, "title": "a", "state": "open", "priority": 3},
        {"item": 2, "title": "b", "state": "done", "priority": 3}]}


@pytest.mark.parametrize("do", ["show", "start", "close", "reopen"])
@pytest.mark.parametrize("number", [0, -1, 2])
def test_unknown_item(run, do, number):
    run("create", title="a")
    assert run(do, item=number) == refused("unknown_item")


def test_unknown_command_comes_before_other_errors(run):
    assert run("delete", item=9, title="") == refused("unknown_command")


def test_start_changes_open_to_doing(run):
    run("create", title="a")
    assert run("start", item=1) == {"ok": True}
    assert run("show", item=1)["state"] == "doing"


@pytest.mark.parametrize("before, state", [
    (["start"], "doing"), (["close"], "done")])
def test_start_needs_an_open_item(run, before, state):
    run("create", title="a")
    for do in before:
        run(do, item=1)
    assert run("start", item=1) == refused("wrong_state")
    assert run("show", item=1)["state"] == state


def test_doing_item_can_be_closed_but_not_reopened(run):
    run("create", title="a")
    run("start", item=1)
    assert run("reopen", item=1) == refused("wrong_state")
    assert run("close", item=1) == {"ok": True}
    assert run("show", item=1)["state"] == "done"


@pytest.fixture
def one_of_each(run):
    """Items 1 to 4 in the states open, doing, done, open."""
    for title in "abcd":
        run("create", title=title)
    run("start", item=2)
    run("close", item=3)
    return run


def listed(answer):
    return [entry["item"] for entry in answer["items"]]


@pytest.mark.parametrize("state, numbers", [
    ("open", [1, 4]), ("doing", [2]), ("done", [3])])
def test_list_by_state(one_of_each, state, numbers):
    assert listed(one_of_each("list", state=state)) == numbers


@pytest.mark.parametrize("state", ["", "closed", "Open", " open"])
def test_list_refuses_other_states(run, state):
    assert run("list", state=state) == refused("bad_value")


@pytest.mark.parametrize("first, numbers", [
    (1, [1]), (2.0, [1, 2]), (4, [1, 2, 3, 4]), (99, [1, 2, 3, 4])])
def test_list_first_entries(one_of_each, first, numbers):
    assert listed(one_of_each("list", first=first)) == numbers


def test_first_counts_after_the_state_filter(one_of_each):
    assert listed(one_of_each("list", state="open", first=2)) == [1, 4]


@pytest.mark.parametrize("first", [0, -1, 1.5, float("inf"), float("nan")])
def test_list_refuses_bad_first(run, first):
    assert run("list", first=first) == refused("bad_value")


def test_set_priority_answers_with_the_value_before(run):
    run("create", title="a")
    assert run("set_priority", item=1, priority=2) == {"ok": True, "before": 3}
    assert run("set_priority", item=1, priority=5.0) == {
        "ok": True, "before": 2}
    assert run("show", item=1)["priority"] == 5
    assert isinstance(run("show", item=1)["priority"], int)


@pytest.mark.parametrize("priority", [1, 5])
def test_set_priority_accepts_the_bounds(run, priority):
    run("create", title="a")
    assert run("set_priority", item=1, priority=priority)["ok"]
    assert run("show", item=1)["priority"] == priority


@pytest.mark.parametrize(
    "priority", [0, 6, -1, 2.5, float("inf"), float("nan")])
def test_set_priority_refuses_other_values(run, priority):
    run("create", title="a")
    assert run("set_priority", item=1, priority=priority) == refused(
        "bad_value")
    assert run("show", item=1)["priority"] == 3


def test_set_priority_checks_the_value_before_the_item(run):
    assert run("set_priority", item=9, priority=0) == refused("bad_value")
    assert run("set_priority", item=9, priority=1) == refused("unknown_item")


@pytest.fixture
def prioritised(one_of_each):
    """Items 1 to 4 with the priorities 3, 1, 5, 5."""
    for number, priority in [(2, 1), (4, 5), (3, 5)]:
        one_of_each("set_priority", item=number, priority=priority)
    return one_of_each


@pytest.mark.parametrize("fields, numbers", [
    ({}, [3, 4, 1, 2]),
    ({"first": 2}, [3, 4]),
    ({"state": "open"}, [4, 1])])
def test_list_is_sorted_by_priority_then_number(prioritised, fields, numbers):
    assert listed(prioritised("list", **fields)) == numbers


def test_list_shows_the_priority(prioritised):
    assert prioritised("list", first=1)["items"] == [
        {"item": 3, "title": "c", "state": "done", "priority": 5}]
