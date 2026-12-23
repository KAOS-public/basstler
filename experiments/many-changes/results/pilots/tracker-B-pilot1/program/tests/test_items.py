import pytest

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def test_create_numbers_items_from_one(run):
    assert run("create", title="a") == {"ok": True, "item": 1}
    assert run("create", title="b") == {"ok": True, "item": 2}


def test_title_is_trimmed(run):
    run("create", title=" \t Paint the door \n")
    assert run("show", item=1) == {
        "ok": True, "item": 1, "title": "Paint the door", "state": "open",
        "priority": 3, "labels": [], "assignee": None, "blocked_by": [], "parent": None,
            "archived": False, "estimate": 0,
    }


@pytest.mark.parametrize("title", ["", "   ", "\t\n"])
def test_empty_title_is_refused_and_uses_no_number(run, title):
    assert run("create", title=title) == refused("bad_value")
    assert run("list") == {"ok": True, "items": []}
    assert run("create", title="a") == {"ok": True, "item": 1}


def test_close_and_reopen(run):
    run("create", title="a")
    assert run("close", item=1) == OK
    assert run("show", item=1)["state"] == "done"
    assert run("reopen", item=1) == OK
    assert run("show", item=1)["state"] == "open"


def test_wrong_state_changes_nothing(run):
    run("create", title="a")
    assert run("reopen", item=1) == refused("wrong_state")
    assert run("show", item=1)["state"] == "open"
    run("close", item=1)
    assert run("close", item=1) == refused("wrong_state")
    assert run("show", item=1)["state"] == "done"


@pytest.mark.parametrize("do", ["show", "start", "close", "reopen"])
@pytest.mark.parametrize("number", [0, -1, 2])
def test_unknown_item(run, do, number):
    run("create", title="a")
    assert run(do, item=number) == refused("unknown_item")


def test_list_shows_all_items_in_order(run):
    run("create", title="a")
    run("create", title="b")
    run("close", item=1)
    assert run("list") == {"ok": True, "items": [
        {"item": 1, "title": "a", "state": "done", "priority": 3},
        {"item": 2, "title": "b", "state": "open", "priority": 3},
    ]}


def test_unknown_command_comes_before_other_errors(run):
    assert run("delete", item=9, title="") == refused("unknown_command")


def item_in(run, state):
    """Create item 1 and bring it into the state."""
    run("create", title="a")
    steps = {"open": [], "doing": ["start"], "done": ["close"]}
    for do in steps[state]:
        run(do, item=1)


def test_start_changes_open_to_doing(run):
    item_in(run, "open")
    assert run("start", item=1) == OK
    assert run("show", item=1)["state"] == "doing"


@pytest.mark.parametrize("do, state", [
    ("start", "doing"), ("start", "done"), ("reopen", "doing"),
])
def test_refused_change_keeps_the_state(run, do, state):
    item_in(run, state)
    assert run(do, item=1) == refused("wrong_state")
    assert run("show", item=1)["state"] == state


def test_close_works_from_doing(run):
    item_in(run, "doing")
    assert run("close", item=1) == OK
    assert run("show", item=1)["state"] == "done"


@pytest.mark.parametrize("state, numbers", [
    ("open", [1, 4]), ("doing", [2]), ("done", [3]),
])
def test_list_by_state(run, state, numbers):
    for title in "abcd":
        run("create", title=title)
    run("start", item=2)
    run("close", item=3)
    answer = run("list", state=state)
    assert answer["ok"]
    assert [item["item"] for item in answer["items"]] == numbers
    assert {item["state"] for item in answer["items"]} == {state}


def test_list_by_state_can_be_empty(run):
    item_in(run, "open")
    assert run("list", state="done") == {"ok": True, "items": []}


@pytest.mark.parametrize("state", ["", "closed", "Open", " open"])
def test_list_refuses_another_state(run, state):
    item_in(run, "open")
    assert run("list", state=state) == refused("bad_value")


def priorities(run):
    return [(entry["item"], entry["priority"])
            for entry in run("list")["items"]]


@pytest.mark.parametrize("priority", [1, 2, 5, 2.0])
def test_set_priority(run, priority):
    run("create", title="a")
    assert run("set_priority", item=1, priority=priority) == OK
    shown = run("show", item=1)["priority"]
    assert shown == priority
    assert isinstance(shown, int)


@pytest.mark.parametrize("state", ["open", "doing", "done"])
def test_set_priority_in_any_state_keeps_the_state(run, state):
    item_in(run, state)
    assert run("set_priority", item=1, priority=4) == OK
    assert run("show", item=1)["state"] == state


@pytest.mark.parametrize("priority", [0, 6, -1, 2.5, float("nan"),
                                      float("inf")])
def test_bad_priority_changes_nothing(run, priority):
    run("create", title="a")
    run("set_priority", item=1, priority=2)
    assert run("set_priority", item=1, priority=priority) == refused(
        "bad_value")
    assert priorities(run) == [(1, 2)]


def test_set_priority_checks_the_value_before_the_item(run):
    assert run("set_priority", item=1, priority=9) == refused("bad_value")
    assert run("set_priority", item=1, priority=1) == refused("unknown_item")


def test_list_is_sorted_by_priority_then_number(run):
    for title in "abcd":
        run("create", title=title)
    run("set_priority", item=4, priority=1)
    run("set_priority", item=1, priority=5)
    assert priorities(run) == [(4, 1), (2, 3), (3, 3), (1, 5)]


def test_list_by_state_is_sorted_by_priority(run):
    for title in "abc":
        run("create", title=title)
    run("set_priority", item=3, priority=1)
    run("close", item=2)
    assert run("list", state="open") == {"ok": True, "items": [
        {"item": 3, "title": "c", "state": "open", "priority": 1},
        {"item": 1, "title": "a", "state": "open", "priority": 3},
    ]}
