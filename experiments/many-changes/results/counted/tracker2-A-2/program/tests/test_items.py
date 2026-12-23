import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tracker import DONE, OPEN, Tracker  # noqa: E402


@pytest.fixture
def tracker():
    return Tracker()


@pytest.fixture
def one_item(tracker):
    tracker.handle({"do": "create", "title": "Paint the door"})
    return tracker


def refused(code):
    return {"ok": False, "error": code}


def listed(tracker):
    return tracker.handle({"do": "list"})["items"]


def test_create_numbers_items_from_one(tracker):
    for number in (1, 2, 3):
        answer = tracker.handle({"do": "create", "title": "x"})
        assert answer == {"ok": True, "item": number}


def test_title_is_trimmed(tracker):
    tracker.handle({"do": "create", "title": " \t Paint the door \n"})
    assert listed(tracker)[0]["title"] == "Paint the door"


def test_long_title_is_accepted(tracker):
    assert tracker.handle({"do": "create", "title": "x" * 100})["ok"]


@pytest.mark.parametrize("title", ["", "   ", "\t\n"])
def test_empty_title_is_refused_and_uses_no_number(tracker, title):
    answer = tracker.handle({"do": "create", "title": title})
    assert answer == refused("bad_value")
    assert listed(tracker) == []
    assert tracker.handle({"do": "create", "title": "x"})["item"] == 1


def test_show(one_item):
    assert one_item.handle({"do": "show", "item": 1}) == {
        "ok": True, "item": 1, "title": "Paint the door", "state": "open",
        "priority": 3, "labels": [], "assignee": None, "blocked_by": [],
        "parent": None, "archived": False, "estimate": 0,
        "sprint": None}


def test_close_and_reopen(one_item):
    assert one_item.handle({"do": "close", "item": 1}) == {"ok": True}
    assert listed(one_item)[0]["state"] == "done"
    assert one_item.handle({"do": "reopen", "item": 1}) == {"ok": True}
    assert listed(one_item)[0]["state"] == "open"


def test_close_done_item(one_item):
    one_item.handle({"do": "close", "item": 1})
    answer = one_item.handle({"do": "close", "item": 1})
    assert answer == refused("wrong_state")
    assert listed(one_item)[0]["state"] == "done"


def test_reopen_open_item(one_item):
    answer = one_item.handle({"do": "reopen", "item": 1})
    assert answer == refused("wrong_state")
    assert listed(one_item)[0]["state"] == "open"


def test_list_shows_all_items_in_order(one_item):
    one_item.handle({"do": "create", "title": "Fix the roof"})
    assert one_item.handle({"do": "list"}) == {"ok": True, "items": [
        {"item": 1, "title": "Paint the door", "state": "open",
         "priority": 3},
        {"item": 2, "title": "Fix the roof", "state": "open",
         "priority": 3},
    ]}


@pytest.mark.parametrize("do", ["show", "start", "close", "reopen"])
@pytest.mark.parametrize("number", [0, 2, -1])
def test_unknown_item(one_item, do, number):
    answer = one_item.handle({"do": do, "item": number})
    assert answer == refused("unknown_item")


def state_of_first(tracker):
    return listed(tracker)[0]["state"]


def test_start(one_item):
    assert one_item.handle({"do": "start", "item": 1}) == {"ok": True}
    assert state_of_first(one_item) == "doing"


@pytest.mark.parametrize("before, state", [("start", "doing"),
                                           ("close", "done")])
def test_start_item_that_is_not_open(one_item, before, state):
    one_item.handle({"do": before, "item": 1})
    answer = one_item.handle({"do": "start", "item": 1})
    assert answer == refused("wrong_state")
    assert state_of_first(one_item) == state


def test_close_started_item(one_item):
    one_item.handle({"do": "start", "item": 1})
    assert one_item.handle({"do": "close", "item": 1}) == {"ok": True}
    assert state_of_first(one_item) == "done"


def test_reopen_started_item(one_item):
    one_item.handle({"do": "start", "item": 1})
    answer = one_item.handle({"do": "reopen", "item": 1})
    assert answer == refused("wrong_state")
    assert state_of_first(one_item) == "doing"


@pytest.fixture
def mixed(tracker):
    """Items 1 to 5 in the states open, doing, done, open, doing."""
    for title in "abcde":
        tracker.handle({"do": "create", "title": title})
    for do, number in [("start", 2), ("close", 3), ("start", 5)]:
        tracker.handle({"do": do, "item": number})
    return tracker


def numbers(tracker, **values):
    answer = tracker.handle({"do": "list", **values})
    assert answer["ok"]
    return [item["item"] for item in answer["items"]]


@pytest.mark.parametrize("values, expected", [
    ({"state": "open"}, [1, 4]),
    ({"state": "doing"}, [2, 5]),
    ({"state": "done"}, [3]),
    ({"first": 1}, [1]),
    ({"first": 3}, [1, 2, 3]),
    ({"first": 99}, [1, 2, 3, 4, 5]),
    ({"state": "doing", "first": 1}, [2]),
])
def test_list_selection(mixed, values, expected):
    assert numbers(mixed, **values) == expected


def test_list_state_without_items(one_item):
    assert numbers(one_item, state="done") == []


@pytest.mark.parametrize("values", [
    {"state": "closed"}, {"state": "Open"}, {"state": ""},
    {"state": None}, {"state": ["open"]},
    {"first": 0}, {"first": -1}, {"first": 1.5}, {"first": "1"},
    {"first": True}, {"first": None},
])
def test_list_bad_value(one_item, values):
    answer = one_item.handle({"do": "list", **values})
    assert answer == refused("bad_value")


def test_unknown_command(tracker):
    answer = tracker.handle({"do": "delete", "item": 9})
    assert answer == refused("unknown_command")


def test_program_answers_each_line_before_the_next():
    with subprocess.Popen(
            [sys.executable, "main.py"], cwd=ROOT, text=True,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE) as program:
        for command, answer in [
                ({"do": "create", "title": "a"}, {"ok": True, "item": 1}),
                ({"do": "nope"}, refused("unknown_command"))]:
            program.stdin.write(json.dumps(command) + "\n")
            program.stdin.flush()
            assert json.loads(program.stdout.readline()) == answer
        program.stdin.close()
    assert program.returncode == 0


def set_priority(tracker, item, priority):
    return tracker.handle(
        {"do": "set_priority", "item": item, "priority": priority})


def priority_of_first(tracker):
    return tracker.handle({"do": "show", "item": 1})["priority"]


def test_set_priority_answers_the_value_before(one_item):
    assert set_priority(one_item, 1, 1) == {"ok": True, "before": 3}
    assert set_priority(one_item, 1, 5) == {"ok": True, "before": 1}
    assert set_priority(one_item, 1, 5) == {"ok": True, "before": 5}
    assert priority_of_first(one_item) == 5


@pytest.mark.parametrize("do", ["start", "close"])
def test_set_priority_in_any_state(one_item, do):
    one_item.handle({"do": do, "item": 1})
    assert set_priority(one_item, 1, 2) == {"ok": True, "before": 3}


@pytest.mark.parametrize("priority", [0, 6, -1, 2.5, 2.0, "2", True, None, []])
def test_set_priority_bad_value(one_item, priority):
    assert set_priority(one_item, 1, priority) == refused("bad_value")
    assert priority_of_first(one_item) == 3


def test_set_priority_without_priority(one_item):
    answer = one_item.handle({"do": "set_priority", "item": 1})
    assert answer == refused("bad_value")


def test_set_priority_unknown_item(one_item):
    assert set_priority(one_item, 2, 1) == refused("unknown_item")


def test_set_priority_checks_value_before_item(one_item):
    assert set_priority(one_item, 2, 9) == refused("bad_value")


@pytest.fixture
def ranked(mixed):
    """The mixed items with priorities 3, 1, 5, 5, 4."""
    for number, priority in [(2, 1), (4, 5), (3, 5), (5, 4)]:
        set_priority(mixed, number, priority)
    return mixed


@pytest.mark.parametrize("values, expected", [
    ({}, [3, 4, 5, 1, 2]),
    ({"first": 3}, [3, 4, 5]),
    ({"state": "open"}, [4, 1]),
    ({"state": "doing", "first": 1}, [5]),
])
def test_list_is_sorted_by_priority_then_number(ranked, values, expected):
    assert numbers(ranked, **values) == expected


def test_list_shows_the_set_priority(one_item):
    set_priority(one_item, 1, 4)
    assert listed(one_item) == [
        {"item": 1, "title": "Paint the door", "state": "open",
         "priority": 4}]


def journal(tracker, item=1, **values):
    return tracker.handle({"do": "journal", "item": item, **values})


def change(field, before, after):
    return {"field": field, "from": before, "to": after, "by": None}


def test_creating_writes_nothing(one_item):
    one_item.handle({"do": "create", "title": "Fix the roof"})
    for number in (1, 2):
        assert journal(one_item, number) == {"ok": True, "entries": []}


def test_journal_begins_with_the_last_command(one_item):
    for do in ("start", "close", "reopen"):
        one_item.handle({"do": do, "item": 1})
    set_priority(one_item, 1, 1)
    assert journal(one_item) == {"ok": True, "entries": [
        change("priority", 3, 1),
        change("state", "done", "open"),
        change("state", "doing", "done"),
        change("state", "open", "doing"),
    ]}


def test_journal_is_kept_per_item(mixed):
    assert journal(mixed, 1)["entries"] == []
    assert journal(mixed, 3)["entries"] == [change("state", "open", "done")]


def test_unchanged_value_and_refused_command_write_nothing(one_item):
    set_priority(one_item, 1, 3)
    set_priority(one_item, 1, 9)
    one_item.handle({"do": "reopen", "item": 1})
    one_item.handle({"do": "show", "item": 1})
    assert journal(one_item)["entries"] == []


def test_changes_of_one_command_are_in_field_order(one_item):
    """No command changes several fields yet, so one is made up here."""
    def rework(command):
        item = one_item._find(command)
        item.title, item.state, item.priority = "New", DONE, 1
        return {}

    one_item._commands["rework"] = rework
    one_item.handle({"do": "start", "item": 1})
    one_item.handle({"do": "rework", "item": 1})
    assert journal(one_item, first=4)["entries"] == [
        change("priority", 3, 1),
        change("state", "doing", "done"),
        change("title", "Paint the door", "New"),
        change("state", "open", "doing"),
    ]


def test_journal_takes_first(one_item):
    one_item.handle({"do": "start", "item": 1})
    one_item.handle({"do": "close", "item": 1})
    newest = change("state", "doing", "done")
    assert journal(one_item, first=1)["entries"] == [newest]
    assert len(journal(one_item, first=9)["entries"]) == 2
    assert len(journal(one_item)["entries"]) == 2


@pytest.mark.parametrize("item, values, code", [
    (2, {}, "unknown_item"),
    (1, {"first": 0}, "bad_value"),
    (2, {"first": True}, "bad_value"),
])
def test_journal_refused(one_item, item, values, code):
    assert journal(one_item, item, **values) == refused(code)


def edit(tracker, title, item=1):
    return tracker.handle({"do": "edit", "item": item, "title": title})


def label(tracker, do, text, item=1):
    return tracker.handle({"do": do, "item": item, "label": text})


def shown(tracker):
    return tracker.handle({"do": "show", "item": 1})


@pytest.mark.parametrize("do", [None, "start", "close"])
def test_edit_changes_the_title_in_any_state(one_item, do):
    if do:
        one_item.handle({"do": do, "item": 1})
    assert edit(one_item, "  Paint both doors\n") == {"ok": True}
    assert shown(one_item)["title"] == "Paint both doors"
    assert journal(one_item, first=1)["entries"] == [
        change("title", "Paint the door", "Paint both doors")]


@pytest.mark.parametrize("item", [1, 2])
@pytest.mark.parametrize("title", ["", " \t", None, 7])
def test_edit_bad_title_is_checked_before_item(one_item, title, item):
    assert edit(one_item, title, item) == refused("bad_value")
    assert shown(one_item)["title"] == "Paint the door"


def test_labels_are_normalized_and_in_alphabetical_order(one_item):
    for text in ("Outside", " \tDoor\n", "wood"):
        assert label(one_item, "add_label", text) == {"ok": True}
    assert shown(one_item)["labels"] == ["door", "outside", "wood"]
    assert label(one_item, "remove_label", " OUTSIDE ") == {"ok": True}
    assert shown(one_item)["labels"] == ["door", "wood"]


def test_label_changes_are_journaled(one_item):
    label(one_item, "add_label", "b")
    label(one_item, "add_label", "a")
    label(one_item, "remove_label", "b")
    assert journal(one_item)["entries"] == [
        change("labels", ["a", "b"], ["a"]),
        change("labels", ["b"], ["a", "b"]),
        change("labels", [], ["b"]),
    ]


def test_label_commands_that_change_nothing(one_item):
    label(one_item, "add_label", "outside")
    assert label(one_item, "add_label", "Outside") == {"ok": True}
    assert label(one_item, "remove_label", "inside") == {"ok": True}
    assert shown(one_item)["labels"] == ["outside"]
    assert len(journal(one_item)["entries"]) == 1


@pytest.mark.parametrize("do", ["add_label", "remove_label"])
@pytest.mark.parametrize("item", [1, 2])
@pytest.mark.parametrize("text", ["", "  \n", None, 7])
def test_bad_label_is_checked_before_item(one_item, do, item, text):
    assert label(one_item, do, text, item) == refused("bad_value")
    assert shown(one_item)["labels"] == []


@pytest.mark.parametrize("values", [
    {"do": "edit", "title": "x"},
    {"do": "add_label", "label": "x"},
    {"do": "remove_label", "label": "x"},
])
def test_title_and_label_commands_on_unknown_item(one_item, values):
    assert one_item.handle({"item": 2, **values}) == refused("unknown_item")


def add_user(tracker, user):
    return tracker.handle({"do": "add_user", "user": user})


def assign(tracker, user, item=1):
    return tracker.handle({"do": "assign", "item": item, "user": user})


@pytest.fixture
def with_ann(one_item):
    add_user(one_item, "ann")
    return one_item


def test_add_user(tracker):
    assert add_user(tracker, "ann") == {"ok": True}
    assert add_user(tracker, "bob") == {"ok": True}


@pytest.mark.parametrize("name", ["ann", "  ann\n"])
def test_add_user_with_a_name_in_use(with_ann, name):
    assert add_user(with_ann, name) == refused("exists")


@pytest.mark.parametrize("name", ["", " \t", None, 7, ["ann"]])
def test_bad_user_name(one_item, name):
    assert add_user(one_item, name) == refused("bad_value")


@pytest.mark.parametrize("do", [None, "start", "close"])
def test_assign_and_unassign_in_any_state(with_ann, do):
    if do:
        with_ann.handle({"do": do, "item": 1})
    assert assign(with_ann, " ann ") == {"ok": True}
    assert shown(with_ann)["assignee"] == "ann"
    assert assign(with_ann, None) == {"ok": True}
    assert shown(with_ann)["assignee"] is None


def test_assignee_changes_are_journaled(with_ann):
    add_user(with_ann, "bob")
    for user in ("ann", "ann", "bob", None):
        assign(with_ann, user)
    assert journal(with_ann)["entries"] == [
        change("assignee", "bob", None),
        change("assignee", "ann", "bob"),
        change("assignee", None, "ann"),
    ]


def test_assign_unknown_user_changes_nothing(with_ann):
    assign(with_ann, "ann")
    assert assign(with_ann, "bob") == refused("unknown_user")
    assert shown(with_ann)["assignee"] == "ann"
    assert len(journal(with_ann)["entries"]) == 1


@pytest.mark.parametrize("user, item, code", [
    ("", 2, "bad_value"),
    (7, 2, "bad_value"),
    ("bob", 2, "unknown_item"),
    (None, 2, "unknown_item"),
])
def test_assign_order_of_errors(one_item, user, item, code):
    assert assign(one_item, user, item) == refused(code)


def test_assign_without_user_is_a_bad_value(with_ann):
    assign(with_ann, "ann")
    answer = with_ann.handle({"do": "assign", "item": 1})
    assert answer == refused("bad_value")
    assert shown(with_ann)["assignee"] == "ann"


def block(tracker, item, by, do="block"):
    return tracker.handle({"do": do, "item": item, "blocker": by})


def unblock(tracker, item, by):
    return block(tracker, item, by, do="unblock")


def blockers(tracker, item=1):
    return tracker.handle({"do": "show", "item": item})["blocked_by"]


@pytest.fixture
def three(tracker):
    for title in "abc":
        tracker.handle({"do": "create", "title": title})
    return tracker


def test_blockers_are_listed_smallest_first_and_journaled(three):
    assert block(three, 1, 3) == {"ok": True}
    assert block(three, 1, 2) == {"ok": True}
    assert blockers(three) == [2, 3]
    assert unblock(three, 1, 3) == {"ok": True}
    assert blockers(three) == [2]
    assert journal(three)["entries"] == [
        change("blocked_by", [2, 3], [2]),
        change("blocked_by", [3], [2, 3]),
        change("blocked_by", [], [3]),
    ]


def test_blocking_twice_or_unblocking_nothing_changes_nothing(three):
    block(three, 1, 2)
    assert block(three, 1, 2) == {"ok": True}
    assert unblock(three, 1, 3) == {"ok": True}
    assert unblock(three, 2, 1) == {"ok": True}
    assert blockers(three) == [2]
    assert len(journal(three)["entries"]) == 1
    assert journal(three, 2)["entries"] == []


@pytest.mark.parametrize("do", ["block", "unblock"])
@pytest.mark.parametrize("item, by", [(9, 1), (1, 9), (9, 9)])
def test_block_unknown_item(three, do, item, by):
    assert block(three, item, by, do) == refused("unknown_item")


def test_done_item_gets_no_new_blocker(three):
    block(three, 1, 2)
    for number in (2, 1):
        three.handle({"do": "close", "item": number})
    assert block(three, 1, 3) == refused("wrong_state")
    assert block(three, 1, 1) == refused("wrong_state")
    assert block(three, 1, 2) == {"ok": True}
    assert blockers(three) == [2]
    assert unblock(three, 1, 2) == {"ok": True}


@pytest.mark.parametrize("item, by", [(1, 1), (2, 1), (3, 1)])
def test_no_item_waits_for_itself(three, item, by):
    block(three, 1, 2)
    block(three, 2, 3)
    before = blockers(three, item)
    assert block(three, item, by) == refused("cycle")
    assert blockers(three, item) == before


def test_shared_blocker_is_no_cycle(three):
    for item, by in [(1, 2), (1, 3), (2, 3)]:
        assert block(three, item, by) == {"ok": True}


@pytest.mark.parametrize("start_first", [False, True])
def test_waiting_item_can_be_started(three, start_first):
    if start_first:
        three.handle({"do": "start", "item": 1})
    block(three, 1, 2)
    if not start_first:
        assert three.handle({"do": "start", "item": 1}) == {"ok": True}
    assert state_of_first(three) == "doing"


def test_waiting_item_is_not_closed(three):
    block(three, 1, 2)
    assert three.handle({"do": "close", "item": 1}) == refused("blocked")
    assert state_of_first(three) == "open"
    assert len(journal(three)["entries"]) == 1


@pytest.mark.parametrize("free", [
    {"do": "close", "item": 2},
    {"do": "unblock", "item": 1, "blocker": 2},
])
def test_item_moves_when_it_no_longer_waits(three, free):
    block(three, 1, 2)
    three.handle(free)
    assert three.handle({"do": "close", "item": 1}) == {"ok": True}


def test_started_item_can_be_blocked_but_not_closed(three):
    three.handle({"do": "start", "item": 1})
    assert block(three, 1, 2) == {"ok": True}
    assert three.handle({"do": "close", "item": 1}) == refused("blocked")
    assert state_of_first(three) == "doing"


def test_done_item_can_be_reopened_while_waiting(three):
    block(three, 1, 2)
    for do, number in [("close", 2), ("close", 1), ("reopen", 2)]:
        three.handle({"do": do, "item": number})
    assert three.handle({"do": "reopen", "item": 1}) == {"ok": True}


def test_wrong_state_comes_before_blocked(three):
    block(three, 1, 2)
    do_all(three, "close", 2, 1)
    do_all(three, "reopen", 2)
    assert three.handle({"do": "close", "item": 1}) == refused("wrong_state")


def test_any_later_command_is_taken_back_completely(three):
    """A made-up command that moves a waiting item and changes other things."""
    def rush(command):
        three._find(command).title = "New"
        three._find(command).state = DONE
        three._users["ann"] = "member"
        three._create({"title": "d"})
        return {}

    three._commands["rush"] = rush
    block(three, 1, 2)
    assert three.handle({"do": "rush", "item": 1}) == refused("blocked")
    assert [item["title"] for item in listed(three)] == ["a", "b", "c"]
    assert state_of_first(three) == "open"
    assert add_user(three, "ann") == {"ok": True}
    assert len(journal(three)["entries"]) == 1


def set_parent(tracker, item, parent):
    return tracker.handle(
        {"do": "set_parent", "item": item, "parent": parent})


def field_of(tracker, name, item):
    return tracker.handle({"do": "show", "item": item})[name]


def states(tracker):
    return [field_of(tracker, "state", number) for number in (1, 2, 3)]


def do_all(tracker, do, *items):
    for item in items:
        assert tracker.handle({"do": do, "item": item})["ok"]


@pytest.fixture
def nested(three):
    """Item 3 is a part of item 2, which is a part of item 1."""
    set_parent(three, 2, 1)
    set_parent(three, 3, 2)
    return three


def test_set_parent_answers_before_and_is_journaled(three):
    assert set_parent(three, 2, 1) == {"ok": True, "before": None}
    assert set_parent(three, 2, 3) == {"ok": True, "before": 1}
    assert set_parent(three, 2, None) == {"ok": True, "before": 3}
    assert field_of(three, "parent", 2) is None
    assert journal(three, 2)["entries"] == [
        change("parent", 3, None),
        change("parent", 1, 3),
        change("parent", None, 1),
    ]


@pytest.mark.parametrize("values", [{}, {"parent": None}, {"parent": 1}])
def test_create_with_parent(one_item, values):
    one_item.handle({"do": "create", "title": "x", **values})
    assert field_of(one_item, "parent", 2) == values.get("parent")
    assert journal(one_item, 2)["entries"] == []


@pytest.mark.parametrize("parent", [2, 9])
def test_create_with_unknown_parent_uses_no_number(one_item, parent):
    command = {"do": "create", "title": "x", "parent": parent}
    assert one_item.handle(command) == refused("unknown_item")
    assert one_item.handle({"do": "create", "title": "x"})["item"] == 2


def test_create_checks_title_before_parent(tracker):
    command = {"do": "create", "title": "", "parent": 9}
    assert tracker.handle(command) == refused("bad_value")


@pytest.mark.parametrize("item, parent", [(9, 1), (1, 9), (9, None)])
def test_set_parent_unknown_item(three, item, parent):
    assert set_parent(three, item, parent) == refused("unknown_item")


def test_set_parent_without_parent_is_a_bad_value(nested):
    answer = nested.handle({"do": "set_parent", "item": 9})
    assert answer == refused("bad_value")


@pytest.mark.parametrize("item, parent", [(1, 1), (1, 2), (1, 3), (2, 3)])
def test_no_item_is_a_part_of_itself(nested, item, parent):
    before = field_of(nested, "parent", item)
    assert set_parent(nested, item, parent) == refused("cycle")
    assert field_of(nested, "parent", item) == before


@pytest.mark.parametrize("do", [None, "start"])
def test_item_with_open_part_is_not_closed(nested, do):
    if do:
        do_all(nested, do, 2)
    answer = nested.handle({"do": "close", "item": 1})
    assert answer == refused("open_parts")
    assert field_of(nested, "state", 1) == "open"


def test_item_is_closed_after_its_parts(nested):
    do_all(nested, "close", 3, 2, 1)
    assert states(nested) == ["done"] * 3
    answer = nested.handle({"do": "close", "item": 1})
    assert answer == refused("wrong_state")


def test_blocked_comes_before_open_parts(nested):
    nested.handle({"do": "create", "title": "d"})
    block(nested, 1, 4)
    assert nested.handle({"do": "close", "item": 1}) == refused("blocked")


def test_reopened_part_opens_all_above(nested):
    do_all(nested, "close", 3, 2, 1)
    do_all(nested, "reopen", 3)
    assert states(nested) == ["open"] * 3
    assert journal(nested, 1, first=1)["entries"] == [
        change("state", "done", "open")]


def test_started_item_above_a_reopened_one_is_opened_too(nested):
    do_all(nested, "close", 3, 2)
    do_all(nested, "start", 1)
    do_all(nested, "reopen", 3)
    assert states(nested) == ["open"] * 3


def test_started_item_stays_when_its_own_part_is_reopened(nested):
    do_all(nested, "close", 3, 2)
    do_all(nested, "start", 1)
    do_all(nested, "reopen", 2)
    assert states(nested) == ["doing", "open", "done"]


@pytest.mark.parametrize("command", [
    {"do": "set_parent", "item": 3, "parent": 2},
    {"do": "create", "title": "d", "parent": 2},
])
def test_done_item_that_gets_an_open_part_is_opened(three, command):
    set_parent(three, 2, 1)
    do_all(three, "close", 2, 1)
    assert three.handle(command)["ok"]
    assert states(three) == ["open", "open", "open"]


def test_done_part_leaves_done_item_done(three):
    do_all(three, "close", 1, 2)
    set_parent(three, 2, 1)
    assert states(three) == ["done", "done", "open"]


def test_any_later_command_opens_unfinished_items(nested):
    def force(command):
        nested._find(command).state = DONE
        return {}

    nested._commands["force"] = force
    assert nested.handle({"do": "force", "item": 1}) == {"ok": True}
    assert field_of(nested, "state", 1) == "open"


@pytest.mark.parametrize("item", [1, 3])
def test_later_command_cannot_close_waiting_item(nested, item):
    """Item 4 waits for item 1, which the command leaves or makes unfinished."""
    nested.handle({"do": "create", "title": "d"})
    do_all(nested, "close", 3, 2, 1)
    block(nested, 4, 1)

    def rush(command):
        nested._find({"item": item}).state = OPEN
        nested._find(command).state = DONE
        return {}

    nested._commands["rush"] = rush
    assert nested.handle({"do": "rush", "item": 4}) == refused("blocked")
    assert states(nested) == ["done"] * 3


@pytest.fixture
def searchable(tracker):
    """Items 1 to 3; 1 and 2 are labelled, 1 is ann's, 3 is done."""
    for title in ("Paint the DOOR", "Fix the doorbell", "Fix the roof"):
        tracker.handle({"do": "create", "title": title})
    add_user(tracker, "ann")
    add_user(tracker, "bob")
    assign(tracker, "ann", 1)
    for item in (1, 2):
        label(tracker, "add_label", "outside", item)
    do_all(tracker, "close", 3)
    set_priority(tracker, 2, 5)
    return tracker


def search(tracker, **values):
    return tracker.handle({"do": "search", **values})


@pytest.mark.parametrize("values, expected", [
    ({}, [2, 1, 3]),
    ({"text": "door"}, [2, 1]),
    ({"text": "  dOoR\n"}, [2, 1]),
    ({"text": "the r"}, [3]),
    ({"text": "window"}, []),
    ({"label": " OutSide "}, [2, 1]),
    ({"label": "out"}, []),
    ({"state": "done"}, [3]),
    ({"assignee": " ann "}, [1]),
    ({"assignee": "bob"}, []),
    ({"assignee": None}, [2, 3]),
    ({"text": "door", "label": "outside", "state": "open",
      "assignee": "ann"}, [1]),
    ({"text": "fix", "state": "open"}, [2]),
    ({"first": 2}, [2, 1]),
    ({"assignee": None, "first": 1}, [2]),
])
def test_search(searchable, values, expected):
    answer = search(searchable, **values)
    assert answer["ok"]
    assert [item["item"] for item in answer["items"]] == expected


def test_search_shows_items_as_list_does(searchable):
    assert search(searchable) == searchable.handle({"do": "list"})


def test_search_ignores_case_beyond_ascii(tracker):
    tracker.handle({"do": "create", "title": "Straße fegen"})
    assert len(search(tracker, text="STRASSE")["items"]) == 1


@pytest.mark.parametrize("values", [
    {"text": ""}, {"text": " "}, {"text": None}, {"text": 7},
    {"label": ""}, {"label": None},
    {"state": "closed"}, {"state": None},
    {"assignee": ""}, {"assignee": 7},
    {"first": 0},
    {"assignee": "eve", "state": "closed"},
    {"assignee": "eve", "first": 0},
])
def test_search_bad_value(searchable, values):
    assert search(searchable, **values) == refused("bad_value")


def test_search_unknown_user(searchable):
    assert search(searchable, assignee="eve") == refused("unknown_user")


def archive(tracker, item=1, do="archive"):
    return tracker.handle({"do": do, "item": item})


def unarchive(tracker, item=1):
    return archive(tracker, item, do="unarchive")


@pytest.fixture
def archived(three):
    """Item 1 is done and archived; items 2 and 3 are open."""
    add_user(three, "ann")
    do_all(three, "close", 1)
    assert archive(three) == {"ok": True}
    return three


def test_archive_and_unarchive_are_shown_and_journaled(archived):
    assert field_of(archived, "archived", 1) is True
    assert unarchive(archived) == {"ok": True}
    assert field_of(archived, "archived", 1) is False
    assert journal(archived, first=2)["entries"] == [
        change("archived", True, False), change("archived", False, True)]
    assert numbers(archived) == [1, 2, 3]


@pytest.mark.parametrize("do", [None, "start"])
def test_only_a_done_item_is_archived(one_item, do):
    if do:
        do_all(one_item, do, 1)
    assert archive(one_item) == refused("wrong_state")
    assert field_of(one_item, "archived", 1) is False


@pytest.mark.parametrize("do", [None, "close"])
def test_unarchive_item_that_is_not_archived(one_item, do):
    if do:
        do_all(one_item, do, 1)
    assert unarchive(one_item) == refused("wrong_state")


@pytest.mark.parametrize("do", ["archive", "unarchive"])
def test_archive_unknown_item(one_item, do):
    assert archive(one_item, 9, do) == refused("unknown_item")


@pytest.mark.parametrize("values", [
    {"do": "list"},
    {"do": "list", "state": "done"},
    {"do": "search"},
    {"do": "search", "text": "a"},
    {"do": "search", "state": "done", "first": 1},
])
def test_archived_item_is_not_listed(archived, values):
    items = archived.handle(values)["items"]
    assert 1 not in [item["item"] for item in items]


def test_first_counts_without_archived_items(archived):
    assert numbers(archived, first=1) == [2]


@pytest.mark.parametrize("values", [
    {"do": "start", "item": 1},
    {"do": "close", "item": 1},
    {"do": "reopen", "item": 1},
    {"do": "archive", "item": 1},
    {"do": "edit", "item": 1, "title": "x"},
    {"do": "edit", "item": 1, "title": "a"},
    {"do": "set_priority", "item": 1, "priority": 1},
    {"do": "add_label", "item": 1, "label": "x"},
    {"do": "remove_label", "item": 1, "label": "x"},
    {"do": "assign", "item": 1, "user": "ann"},
    {"do": "block", "item": 1, "blocker": 2},
    {"do": "block", "item": 1, "blocker": 1},
    {"do": "block", "item": 2, "blocker": 1},
    {"do": "unblock", "item": 1, "blocker": 2},
    {"do": "unblock", "item": 2, "blocker": 1},
    {"do": "set_parent", "item": 1, "parent": None},
    {"do": "set_parent", "item": 1, "parent": 1},
    {"do": "set_parent", "item": 2, "parent": 1},
    {"do": "create", "title": "d", "parent": 1},
])
def test_command_on_archived_item_is_refused(archived, values):
    before = [archived.handle({"do": do, "item": 1})
              for do in ("show", "journal")]
    assert archived.handle(values) == refused("archived")
    assert before == [archived.handle({"do": do, "item": 1})
                      for do in ("show", "journal")]
    assert numbers(archived) == [2, 3]
    assert field_of(archived, "parent", 2) is None
    assert blockers(archived, 2) == []
    assert archived.handle({"do": "create", "title": "d"})["item"] == 4


@pytest.mark.parametrize("values, code", [
    ({"do": "edit", "item": 1, "title": ""}, "bad_value"),
    ({"do": "block", "item": 1, "blocker": 9}, "unknown_item"),
    ({"do": "set_parent", "item": 1, "parent": 9}, "unknown_item"),
    ({"do": "assign", "item": 1, "user": "eve"}, "unknown_user"),
])
def test_errors_before_archived(archived, values, code):
    assert archived.handle(values) == refused(code)


def test_archived_item_counts_as_done_for_waiting_items(three):
    block(three, 2, 1)
    do_all(three, "close", 1)
    archive(three)
    do_all(three, "start", 2)
    do_all(three, "close", 2)
    assert blockers(three, 2) == [1]


@pytest.mark.parametrize("values", [
    {"do": "reopen", "item": 3},
    {"do": "create", "title": "d", "parent": 3},
    {"do": "set_parent", "item": 4, "parent": 3},
])
def test_command_that_would_open_archived_item_is_refused(nested, values):
    nested.handle({"do": "create", "title": "d"})
    do_all(nested, "close", 3, 2, 1)
    archive(nested, 1)
    assert nested.handle(values) == refused("archived")
    assert states(nested) == ["done"] * 3
    assert field_of(nested, "parent", 4) is None
    assert journal(nested, 3, first=1)["entries"] == [
        change("state", "open", "done")]
    assert nested.handle({"do": "create", "title": "e"})["item"] == 5


def test_part_of_archived_item_can_be_changed_and_moved_away(nested):
    do_all(nested, "close", 3, 2, 1)
    archive(nested, 1)
    assert edit(nested, "x", 2) == {"ok": True}
    assert set_parent(nested, 2, None) == {"ok": True, "before": 1}


def test_later_command_cannot_change_archived_item(archived):
    """Made-up commands that reach an archived item without naming it."""
    def sweep(command):
        for item in archived._items.values():
            item.labels.add("swept")
        return {}

    def rush(command):
        archived._items[1].title = "New"
        archived._find(command).state = DONE
        return {}

    archived._commands.update(sweep=sweep, rush=rush)
    assert archived.handle({"do": "sweep"}) == refused("archived")
    block(archived, 2, 3)
    assert archived.handle({"do": "rush", "item": 2}) == refused("archived")
    assert field_of(archived, "labels", 2) == []
    assert field_of(archived, "title", 1) == "a"
    assert field_of(archived, "state", 2) == "open"


def set_estimate(tracker, hours, item=1):
    return tracker.handle(
        {"do": "set_estimate", "item": item, "hours": hours})


def load(tracker, user="ann"):
    return tracker.handle({"do": "load", "user": user})


def loaded(hours, count, share):
    return {"ok": True, "hours": hours, "count": count, "share": share}


def test_set_estimate_answers_before_and_is_journaled(one_item):
    assert set_estimate(one_item, 5) == {"ok": True, "before": 0}
    assert set_estimate(one_item, 0) == {"ok": True, "before": 5}
    assert field_of(one_item, "estimate", 1) == 0
    assert journal(one_item)["entries"] == [
        change("estimate", 5, 0), change("estimate", 0, 5)]


@pytest.mark.parametrize("item", [1, 9])
@pytest.mark.parametrize("hours", [-1, 1.5, 2.0, "2", True, None, []])
def test_set_estimate_bad_value_is_checked_first(one_item, hours, item):
    assert set_estimate(one_item, hours, item) == refused("bad_value")
    assert field_of(one_item, "estimate", 1) == 0


def test_set_estimate_without_hours(one_item):
    answer = one_item.handle({"do": "set_estimate", "item": 1})
    assert answer == refused("bad_value")


def test_set_estimate_unknown_item(one_item):
    assert set_estimate(one_item, 1, 9) == refused("unknown_item")


def test_set_estimate_of_done_and_archived_item(one_item):
    do_all(one_item, "close", 1)
    assert set_estimate(one_item, 2) == {"ok": True, "before": 0}
    archive(one_item)
    assert set_estimate(one_item, 3) == refused("archived")
    assert field_of(one_item, "estimate", 1) == 2


@pytest.fixture
def estimated(three):
    """Items 1 and 2 are ann's; the estimates are 1, 2 and 4."""
    add_user(three, "ann")
    for item, hours in [(1, 1), (2, 2), (3, 4)]:
        set_estimate(three, hours, item)
    assign(three, "ann", 1)
    assign(three, "ann", 2)
    return three


def test_load_rounds_the_share_down(estimated):
    assert load(estimated, " ann ") == loaded(3, 2, 42)


def test_load_leaves_out_done_and_archived_hours(estimated):
    do_all(estimated, "close", 1)
    assert load(estimated) == loaded(2, 1, 33)
    archive(estimated)
    assert load(estimated) == loaded(2, 1, 33)
    do_all(estimated, "close", 3)
    assert load(estimated) == loaded(2, 1, 100)


def test_load_counts_hours_of_reopened_item_again(estimated):
    do_all(estimated, "close", 1)
    do_all(estimated, "reopen", 1)
    assert load(estimated) == loaded(3, 2, 42)


def test_load_counts_items_without_hours(three):
    add_user(three, "ann")
    assert load(three) == loaded(0, 0, 100)
    assign(three, "ann", 1)
    assert load(three) == loaded(0, 1, 100)
    set_estimate(three, 5, 2)
    assert load(three) == loaded(0, 1, 0)


@pytest.mark.parametrize("user, code", [
    ("", "bad_value"), (None, "bad_value"), (7, "bad_value"),
    ("eve", "unknown_user"),
])
def test_load_refused(estimated, user, code):
    assert load(estimated, user) == refused(code)
