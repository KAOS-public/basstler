import pytest
from conftest import refused


def test_create_numbers_items_from_one(run):
    assert run("create", title="a") == {"ok": True, "item": 1}
    assert run("create", title="b") == {"ok": True, "item": 2}


def test_create_drops_white_space_around_title(run):
    run("create", title=" \t Paint the door \n")
    assert run("show", item=1)["title"] == "Paint the door"


@pytest.mark.parametrize("title", ["", "   ", "\t\n"])
def test_create_refuses_empty_title_and_uses_no_number(run, title):
    assert run("create", title=title) == refused("bad_value")
    assert run("list") == {"ok": True, "items": []}
    assert run("create", title="a") == {"ok": True, "item": 1}


def test_title_may_be_longer_than_a_name(run):
    title = "a title of far more than twelve characters"
    run("create", title=title)
    assert run("show", item=1)["title"] == title


def test_show(run):
    run("create", title="Paint the door")
    assert run("show", item=1) == {
        "ok": True, "item": 1, "title": "Paint the door", "state": "open",
        "priority": 3, "labels": [], "assignee": None, "blocked_by": [],
        "parent": None, "archived": False, "estimate": 0, "sprint": None,
    }


def test_close_and_reopen(run):
    run("create", title="a")
    assert run("close", item=1) == {"ok": True}
    assert run("show", item=1)["state"] == "done"
    assert run("reopen", item=1) == {"ok": True}
    assert run("show", item=1)["state"] == "open"


def test_close_done_item_is_refused(run):
    run("create", title="a")
    run("close", item=1)
    assert run("close", item=1) == refused("wrong_state")
    assert run("show", item=1)["state"] == "done"


def test_reopen_open_item_is_refused(run):
    run("create", title="a")
    assert run("reopen", item=1) == refused("wrong_state")
    assert run("show", item=1)["state"] == "open"


def test_list(run):
    run("create", title="a")
    run("create", title="b")
    run("close", item=2)
    assert run("list") == {"ok": True, "items": [
        {"item": 1, "title": "a", "state": "open", "priority": 3},
        {"item": 2, "title": "b", "state": "done", "priority": 3},
    ]}


@pytest.mark.parametrize("do", ["show", "start", "close", "reopen", "journal"])
@pytest.mark.parametrize("number", [0, 2, -1])
def test_unknown_item(run, do, number):
    run("create", title="a")
    assert run(do, item=number) == refused("unknown_item")


def test_unknown_command_comes_before_other_errors(run):
    assert run("delete", item=9, title="") == refused("unknown_command")


def test_start(run):
    run("create", title="a")
    assert run("start", item=1) == {"ok": True}
    assert run("show", item=1)["state"] == "doing"


@pytest.mark.parametrize("before", [["start"], ["close"]])
def test_start_is_refused_unless_open(run, before):
    run("create", title="a")
    for do in before:
        run(do, item=1)
    shown = run("show", item=1)
    assert run("start", item=1) == refused("wrong_state")
    assert run("show", item=1) == shown


def test_close_started_item(run):
    run("create", title="a")
    run("start", item=1)
    assert run("close", item=1) == {"ok": True}
    assert run("show", item=1)["state"] == "done"


def test_reopen_started_item_is_refused(run):
    run("create", title="a")
    run("start", item=1)
    assert run("reopen", item=1) == refused("wrong_state")
    assert run("show", item=1)["state"] == "doing"


@pytest.fixture
def one_of_each_and_more(run):
    """Items 1 to 4 in the states open, doing, done, open."""
    for title in "abcd":
        run("create", title=title)
    run("start", item=2)
    run("close", item=3)


def numbers(answer):
    return [entry["item"] for entry in answer["items"]]


@pytest.mark.usefixtures("one_of_each_and_more")
@pytest.mark.parametrize("fields, expected", [
    ({"state": "open"}, [1, 4]),
    ({"state": "doing"}, [2]),
    ({"state": "done"}, [3]),
    ({"first": 1}, [1]),
    ({"first": 3}, [1, 2, 3]),
    ({"first": 2.0}, [1, 2]),
    ({"first": 99}, [1, 2, 3, 4]),
    ({"state": "open", "first": 1}, [1]),
    ({"state": "done", "first": 5}, [3]),
])
def test_list_filtered_and_shortened(run, fields, expected):
    assert numbers(run("list", **fields)) == expected


def test_list_of_state_without_items_is_empty(run):
    run("create", title="a")
    assert run("list", state="done") == {"ok": True, "items": []}


@pytest.mark.parametrize("fields", [
    {"state": "closed"}, {"state": ""}, {"state": "Open"},
    {"first": 0}, {"first": -1}, {"first": 1.5},
    {"first": float("inf")}, {"first": float("nan")},
])
def test_list_refuses_bad_values(run, fields):
    assert run("list", **fields) == refused("bad_value")


def test_set_priority_answers_the_priority_before(run):
    run("create", title="a")
    assert run("set_priority", item=1, priority=1) == {"ok": True, "before": 3}
    assert run("set_priority", item=1, priority=5.0) == {
        "ok": True, "before": 1
    }
    assert run("set_priority", item=1, priority=5) == {"ok": True, "before": 5}
    assert repr(run("show", item=1)["priority"]) == "5"


def test_set_priority_of_done_item(run):
    run("create", title="a")
    run("close", item=1)
    assert run("set_priority", item=1, priority=2) == {"ok": True, "before": 3}


@pytest.mark.parametrize("priority", [
    0, 6, -1, 2.5, float("inf"), float("nan"),
])
def test_set_priority_refuses_bad_values(run, priority):
    run("create", title="a")
    assert run("set_priority", item=1, priority=priority) == refused(
        "bad_value"
    )
    assert run("show", item=1)["priority"] == 3


def test_set_priority_order_of_errors(run):
    assert run("set_priority", item=9, priority=9) == refused("bad_value")
    assert run("set_priority", item=9, priority=2) == refused("unknown_item")


@pytest.mark.usefixtures("one_of_each_and_more")
@pytest.mark.parametrize("fields, expected", [
    ({}, [4, 2, 3, 1]),
    ({"first": 2}, [4, 2]),
    ({"state": "open"}, [4, 1]),
    ({"state": "open", "first": 1}, [4]),
])
def test_list_is_sorted_by_priority_then_number(run, fields, expected):
    for item, priority in [(4, 5), (3, 4), (2, 4), (1, 1)]:
        run("set_priority", item=item, priority=priority)
    assert numbers(run("list", **fields)) == expected
