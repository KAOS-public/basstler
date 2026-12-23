import json
import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"
OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


@pytest.fixture
def send():
    """Sends one command to a running program and waits for its answer."""
    with subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        encoding="utf-8",
    ) as program:

        def exchange(do, **fields):
            program.stdin.write(json.dumps({"do": do, **fields}) + "\n")
            program.stdin.flush()
            return json.loads(program.stdout.readline())

        yield exchange
        program.stdin.close()
    assert program.returncode == 0


def test_create_numbers_items_and_trims_titles(send):
    assert send("create", title="  Paint the door \t") == {**OK, "item": 1}
    assert send("create", title="Fix the roof") == {**OK, "item": 2}
    assert send("show", item=1) == {
        **OK, "item": 1, "title": "Paint the door", "state": "open",
        "priority": 3, "labels": [], "assignee": None, "blocked_by": [], "parent": None,
         "archived": False, "estimate": 0, "sprint": None}


@pytest.mark.parametrize("title", ["", "   ", "\t\n"])
def test_empty_title_is_refused_and_uses_no_number(send, title):
    assert send("create", title=title) == refused("bad_value")
    assert send("list") == {**OK, "items": []}
    assert send("create", title="Next") == {**OK, "item": 1}


def test_long_title_is_accepted(send):
    title = "Paint the front door and the back door"
    send("create", title=title)
    assert send("show", item=1)["title"] == title


def test_close_and_reopen(send):
    send("create", title="Paint the door")
    assert send("close", item=1) == OK
    assert send("show", item=1)["state"] == "done"
    assert send("reopen", item=1) == OK
    assert send("show", item=1)["state"] == "open"


def test_wrong_state_changes_nothing(send):
    send("create", title="Paint the door")
    assert send("reopen", item=1) == refused("wrong_state")
    assert send("show", item=1)["state"] == "open"
    send("close", item=1)
    assert send("close", item=1) == refused("wrong_state")
    assert send("show", item=1)["state"] == "done"


def test_list_shows_all_items(send):
    send("create", title="Paint the door")
    send("create", title="Türe ölen")
    send("close", item=2)
    assert send("list") == {**OK, "items": [
        {"item": 1, "title": "Paint the door", "state": "open",
         "priority": 3, "labels": [], "assignee": None, "blocked_by": [], "parent": None,
         "archived": False, "estimate": 0, "sprint": None},
        {"item": 2, "title": "Türe ölen", "state": "done", "priority": 3,
         "labels": [], "assignee": None, "blocked_by": [], "parent": None,
         "archived": False, "estimate": 0, "sprint": None},
    ]}


@pytest.mark.parametrize("do", ["show", "start", "close", "reopen"])
@pytest.mark.parametrize("number", [0, -1, 2])
def test_unknown_item(send, do, number):
    send("create", title="Paint the door")
    assert send(do, item=number) == refused("unknown_item")


def test_unknown_command_comes_first(send):
    assert send("delete", item=9, title="") == refused("unknown_command")


def add_one_per_state(send):
    for title in ["Waiting", "Running", "Finished"]:
        send("create", title=title)
    send("start", item=2)
    send("close", item=3)


def listed(send, **fields):
    return [item["item"] for item in send("list", **fields)["items"]]


def test_start_then_close(send):
    send("create", title="Paint the door")
    assert send("start", item=1) == OK
    assert send("show", item=1)["state"] == "doing"
    assert send("close", item=1) == OK
    assert send("show", item=1)["state"] == "done"


@pytest.mark.parametrize("number, do, state", [
    (2, "start", "doing"),
    (2, "reopen", "doing"),
    (3, "start", "done"),
])
def test_wrong_state_with_start(send, number, do, state):
    add_one_per_state(send)
    assert send(do, item=number) == refused("wrong_state")
    assert send("show", item=number)["state"] == state


@pytest.mark.parametrize("state, numbers", [
    ("open", [1]), ("doing", [2]), ("done", [3])])
def test_list_by_state(send, state, numbers):
    add_one_per_state(send)
    assert listed(send, state=state) == numbers


@pytest.mark.parametrize("state", ["closed", "Open", "", None, 1, ["open"]])
def test_list_refuses_other_states(send, state):
    assert send("list", state=state) == refused("bad_value")


@pytest.mark.parametrize("first, numbers", [
    (1, [1]), (2, [1, 2]), (3, [1, 2, 3]), (10**30, [1, 2, 3])])
def test_list_first(send, first, numbers):
    add_one_per_state(send)
    assert listed(send, first=first) == numbers


def test_first_counts_after_the_state_filter(send):
    add_one_per_state(send)
    send("create", title="Also finished")
    send("close", item=4)
    assert listed(send, state="done", first=1) == [3]


@pytest.mark.parametrize("first", [0, -1, 1.5, 2.0, "1", True, None, [1]])
def test_list_refuses_bad_first(send, first):
    assert send("list", first=first) == refused("bad_value")


def test_set_priority_answers_with_the_value_before(send):
    send("create", title="Paint the door")
    assert send("set_priority", item=1, priority=2) == {**OK, "before": 3}
    assert send("set_priority", item=1, priority=5) == {**OK, "before": 2}
    assert send("set_priority", item=1, priority=5) == {**OK, "before": 5}
    assert send("set_priority", item=1, priority=1) == {**OK, "before": 5}
    assert send("show", item=1)["priority"] == 1


@pytest.mark.parametrize(
    "priority", [0, 6, -1, 2.0, 2.5, "2", True, None, [2]])
def test_set_priority_refuses_bad_values(send, priority):
    send("create", title="Paint the door")
    assert send("set_priority", item=1, priority=priority) == refused(
        "bad_value")
    assert send("show", item=1)["priority"] == 3


def test_set_priority_checks_the_value_before_the_item(send):
    assert send("set_priority", item=9, priority=9) == refused("bad_value")
    assert send("set_priority", item=9, priority=2) == refused("unknown_item")


def test_set_priority_works_in_every_state(send):
    add_one_per_state(send)
    for number in [1, 2, 3]:
        answer = send("set_priority", item=number, priority=4)
        assert answer == {**OK, "before": 3}


def add_with_priorities(send, *priorities):
    for number, priority in enumerate(priorities, start=1):
        send("create", title=f"Task {number}")
        send("set_priority", item=number, priority=priority)


def test_list_is_sorted_by_priority_then_number(send):
    add_with_priorities(send, 2, 4, 1, 4, 5)
    assert listed(send) == [5, 2, 4, 1, 3]
    assert send("list", first=1) == {**OK, "items": [
        {"item": 5, "title": "Task 5", "state": "open", "priority": 5,
         "labels": [], "assignee": None, "blocked_by": [], "parent": None,
         "archived": False, "estimate": 0, "sprint": None}]}


def test_list_by_state_is_sorted_before_first_applies(send):
    add_with_priorities(send, 2, 4, 5)
    send("close", item=3)
    assert listed(send, state="open") == [2, 1]
    assert listed(send, state="open", first=1) == [2]


def entry(field, before, after, by=None):
    return {"field": field, "from": before, "to": after, "by": by}


def journal(send, number=1, **fields):
    answer = send("journal", item=number, **fields)
    assert answer["ok"]
    return answer["entries"]


def test_creating_writes_nothing_in_the_journal(send):
    send("create", title="Paint the door")
    assert send("journal", item=1) == {**OK, "entries": []}


def test_journal_begins_with_the_last_command(send):
    send("create", title="Paint the door")
    send("start", item=1)
    send("set_priority", item=1, priority=1)
    send("close", item=1)
    send("reopen", item=1)
    assert journal(send) == [
        entry("state", "done", "open"),
        entry("state", "doing", "done"),
        entry("priority", 3, 1),
        entry("state", "open", "doing"),
    ]


def test_journal_skips_commands_that_change_nothing(send):
    send("create", title="Paint the door")
    send("set_priority", item=1, priority=3)
    send("reopen", item=1)
    send("set_priority", item=1, priority=9)
    send("show", item=1)
    send("list")
    send("journal", item=1)
    assert journal(send) == []


def test_each_item_has_its_own_journal(send):
    send("create", title="Paint the door")
    send("create", title="Fix the roof")
    send("start", item=2)
    assert journal(send, 1) == []
    assert journal(send, 2) == [entry("state", "open", "doing")]


def test_journal_first(send):
    send("create", title="Paint the door")
    send("start", item=1)
    send("close", item=1)
    assert journal(send, first=1) == [entry("state", "doing", "done")]
    assert len(journal(send, first=5)) == 2


def test_journal_refusals(send):
    assert send("journal", item=1) == refused("unknown_item")
    assert send("journal", item=1, first=0) == refused("bad_value")


def test_edit_changes_the_title_and_trims_it(send):
    send("create", title="Paint the door")
    assert send("edit", item=1, title="  Paint both doors\t") == OK
    assert send("show", item=1)["title"] == "Paint both doors"
    assert journal(send) == [
        entry("title", "Paint the door", "Paint both doors")]


@pytest.mark.parametrize("title", ["", "  \t\n"])
def test_edit_refuses_an_empty_title(send, title):
    send("create", title="Paint the door")
    assert send("edit", item=1, title=title) == refused("bad_value")
    assert send("show", item=1)["title"] == "Paint the door"
    assert journal(send) == []


def test_labels_are_kept_in_alphabetical_order(send):
    send("create", title="Paint the door")
    for label in ["wood", "  Outside\t", "paint"]:
        assert send("add_label", item=1, label=label) == OK
    assert send("show", item=1)["labels"] == ["outside", "paint", "wood"]
    assert send("list")["items"][0]["labels"] == ["outside", "paint", "wood"]
    assert send("remove_label", item=1, label=" PAINT ") == OK
    assert send("show", item=1)["labels"] == ["outside", "wood"]


def test_labels_belong_to_one_item(send):
    send("create", title="Paint the door")
    send("create", title="Fix the roof")
    send("add_label", item=2, label="outside")
    assert send("show", item=1)["labels"] == []


def test_labels_in_the_journal_change_only_when_the_list_does(send):
    send("create", title="Paint the door")
    assert send("remove_label", item=1, label="outside") == OK
    send("add_label", item=1, label="Outside")
    assert send("add_label", item=1, label="outside ") == OK
    assert send("remove_label", item=1, label="inside") == OK
    send("remove_label", item=1, label="outside")
    assert journal(send) == [
        entry("labels", ["outside"], []),
        entry("labels", [], ["outside"]),
    ]


@pytest.mark.parametrize("do", ["add_label", "remove_label"])
def test_label_refusals(send, do):
    assert send(do, item=9, label=" \t ") == refused("bad_value")
    assert send(do, item=9, label="outside") == refused("unknown_item")


def test_edit_checks_the_title_before_the_item(send):
    assert send("edit", item=9, title=" ") == refused("bad_value")
    assert send("edit", item=9, title="Door") == refused("unknown_item")
