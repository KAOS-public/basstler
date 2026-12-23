import json
import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"


@pytest.fixture
def send():
    """Sends one command to a running program and reads its answer."""
    process = subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )

    def exchange(do, **fields):
        process.stdin.write(json.dumps({"do": do, **fields}) + "\n")
        process.stdin.flush()
        return json.loads(process.stdout.readline())

    yield exchange
    process.stdin.close()
    assert process.wait(timeout=5) == 0
    process.stdout.close()


@pytest.fixture
def one(send):
    """A program with item 1."""
    send("create", title="a")
    return send


def refused(code):
    return {"ok": False, "error": code}


def test_create_numbers_items_and_trims_titles(send):
    assert send("create", title="  Paint the door \t") == {"ok": True, "item": 1}
    assert send("create", title="Fix the roof") == {"ok": True, "item": 2}
    assert send("show", item=1) == {
        "ok": True, "item": 1, "title": "Paint the door", "state": "open",
        "priority": 3, "labels": [], "blocked_by": [],
        "assignee": None, "parent": None, "archived": False, "estimate": 0,
        "sprint": None}


def test_long_title_is_accepted(send):
    assert send("create", title="x" * 100) == {"ok": True, "item": 1}


@pytest.mark.parametrize("title", ["", "   ", "\t\n"])
def test_empty_title_is_refused_and_uses_no_number(send, title):
    assert send("create", title=title) == refused("bad_value")
    assert send("list") == {"ok": True, "items": []}
    assert send("create", title="a") == {"ok": True, "item": 1}


def test_close_and_reopen(send):
    send("create", title="a")
    assert send("close", item=1) == {"ok": True}
    assert send("show", item=1)["state"] == "done"
    assert send("reopen", item=1) == {"ok": True}
    assert send("show", item=1)["state"] == "open"


def test_wrong_state_changes_nothing(send):
    send("create", title="a")
    assert send("reopen", item=1) == refused("wrong_state")
    assert send("show", item=1)["state"] == "open"
    send("close", item=1)
    assert send("close", item=1) == refused("wrong_state")
    assert send("show", item=1)["state"] == "done"


@pytest.mark.parametrize("do", ["show", "start", "close", "reopen"])
@pytest.mark.parametrize("number", [0, -1, 2])
def test_unknown_item(send, do, number):
    send("create", title="a")
    assert send(do, item=number) == refused("unknown_item")


def test_unknown_command_comes_before_other_errors(send):
    assert send("delete", item=9, title="") == refused("unknown_command")
    assert send("list") == {"ok": True, "items": []}


def test_list_gives_all_items_in_number_order(send):
    send("create", title="a")
    send("create", title="b")
    send("close", item=1)
    assert send("list") == {"ok": True, "items": [
        {"item": 1, "title": "a", "state": "done", "priority": 3},
        {"item": 2, "title": "b", "state": "open", "priority": 3},
    ]}


def test_start_moves_open_to_doing(send):
    send("create", title="a")
    assert send("start", item=1) == {"ok": True}
    assert send("show", item=1)["state"] == "doing"


@pytest.mark.parametrize("before", [["start"], ["close"]])
def test_start_is_refused_unless_open(send, before):
    send("create", title="a")
    for do in before:
        send(do, item=1)
    state = send("show", item=1)["state"]
    assert send("start", item=1) == refused("wrong_state")
    assert send("show", item=1)["state"] == state


def test_doing_can_be_closed_but_not_reopened(send):
    send("create", title="a")
    send("start", item=1)
    assert send("reopen", item=1) == refused("wrong_state")
    assert send("close", item=1) == {"ok": True}
    assert send("show", item=1)["state"] == "done"


@pytest.fixture
def mixed(send):
    """Items 1 to 4 in the states open, doing, done, open."""
    for title in "abcd":
        send("create", title=title)
    send("start", item=2)
    send("close", item=3)
    return send


def numbers(answer):
    return [entry["item"] for entry in answer["items"]]


@pytest.mark.parametrize(
    "state, expected", [("open", [1, 4]), ("doing", [2]), ("done", [3])])
def test_list_by_state(mixed, state, expected):
    assert numbers(mixed("list", state=state)) == expected


@pytest.mark.parametrize("state", ["closed", "Open", "", None, 1, ["open"]])
def test_list_refuses_other_states(send, state):
    assert send("list", state=state) == refused("bad_value")


@pytest.mark.parametrize("first, expected", [
    (1, [1]), (2, [1, 2]), (2.0, [1, 2]), (4, [1, 2, 3, 4]),
    (99, [1, 2, 3, 4])])
def test_list_first(mixed, first, expected):
    assert numbers(mixed("list", first=first)) == expected


def test_first_applies_after_the_state_filter(mixed):
    assert numbers(mixed("list", state="done", first=1)) == [3]
    assert numbers(mixed("list", state="open", first=1)) == [1]


@pytest.mark.parametrize("first", [0, -1, 1.5, "1", True, None, [1]])
def test_bad_first(mixed, first):
    assert mixed("list", first=first) == refused("bad_value")


def test_first_is_ignored_by_other_commands(send):
    assert send("create", title="a", first=0) == {"ok": True, "item": 1}
    assert send("start", item=1, first=0)["ok"]


def test_set_priority_answers_the_value_before(send):
    send("create", title="a")
    assert send("set_priority", item=1, priority=1) == {"ok": True, "before": 3}
    assert send("set_priority", item=1, priority=5.0) == {
        "ok": True, "before": 1}
    assert send("set_priority", item=1, priority=5) == {"ok": True, "before": 5}
    assert send("show", item=1)["priority"] == 5


def test_set_priority_works_on_done_items(send):
    send("create", title="a")
    send("close", item=1)
    assert send("set_priority", item=1, priority=2) == {"ok": True, "before": 3}


@pytest.mark.parametrize("priority", [0, 6, -1, 2.5, "2", True, None, [2]])
@pytest.mark.parametrize("number", [1, 9])
def test_bad_priority_comes_first_and_changes_nothing(send, priority, number):
    send("create", title="a")
    answer = send("set_priority", item=number, priority=priority)
    assert answer == refused("bad_value")
    assert send("show", item=1)["priority"] == 3


def test_set_priority_of_unknown_item(send):
    assert send("set_priority", item=1, priority=2) == refused("unknown_item")


def test_list_is_sorted_by_priority_then_number(mixed):
    mixed("set_priority", item=4, priority=5)
    mixed("set_priority", item=3, priority=5)
    mixed("set_priority", item=1, priority=1)
    assert numbers(mixed("list")) == [3, 4, 2, 1]
    assert numbers(mixed("list", first=2)) == [3, 4]
    assert numbers(mixed("list", state="open")) == [4, 1]
    assert mixed("list", first=1)["items"] == [
        {"item": 3, "title": "c", "state": "done", "priority": 5}]


def test_set_priority_ignores_first(send):
    send("create", title="a")
    answer = send("set_priority", item=1, priority=2, first=0)
    assert answer == {"ok": True, "before": 3}


def entry(field, old, new, by=None):
    return {"field": field, "from": old, "to": new, "by": by}


def journal(*entries):
    return {"ok": True, "entries": list(entries)}


def test_creating_writes_nothing_in_the_journal(send):
    send("create", title="a")
    assert send("journal", item=1) == journal()


def test_journal_begins_with_the_last_change(send):
    send("create", title="a")
    send("start", item=1)
    send("set_priority", item=1, priority=1)
    send("close", item=1)
    send("reopen", item=1)
    assert send("journal", item=1) == journal(
        entry("state", "done", "open"),
        entry("state", "doing", "done"),
        entry("priority", 3, 1),
        entry("state", "open", "doing"),
    )


def test_each_item_has_its_own_journal(mixed):
    assert mixed("journal", item=1) == journal()
    assert mixed("journal", item=2) == journal(entry("state", "open", "doing"))
    assert mixed("journal", item=3) == journal(entry("state", "open", "done"))


def test_unchanged_values_and_refusals_write_nothing(send):
    send("create", title="a")
    send("set_priority", item=1, priority=3)
    send("set_priority", item=1, priority=9)
    send("reopen", item=1)
    send("show", item=1)
    send("list")
    assert send("journal", item=1) == journal()


def test_journal_first(send):
    send("create", title="a")
    send("start", item=1)
    send("close", item=1)
    latest = entry("state", "doing", "done")
    assert send("journal", item=1, first=1) == journal(latest)
    assert send("journal", item=1, first=9) == journal(
        latest, entry("state", "open", "doing"))


@pytest.mark.parametrize("fields, code", [
    ({"item": 9}, "unknown_item"),
    ({"item": 1, "first": 0}, "bad_value"),
    ({"item": 9, "first": 0}, "bad_value"),
])
def test_journal_errors(send, fields, code):
    send("create", title="a")
    assert send("journal", **fields) == refused(code)
