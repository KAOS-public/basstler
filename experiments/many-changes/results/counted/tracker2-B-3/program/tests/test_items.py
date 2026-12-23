import json
import subprocess
import sys
from pathlib import Path

import pytest

from tracker import Tracker

MAIN = Path(__file__).resolve().parent.parent / "main.py"


@pytest.fixture
def send():
    """Send one command to a running program and return its answer."""
    with subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as program:

        def send_command(do, **fields):
            program.stdin.write(json.dumps({"do": do, **fields}) + "\n")
            program.stdin.flush()
            return json.loads(program.stdout.readline())

        yield send_command
        program.stdin.close()


def ok(**fields):
    return {"ok": True, **fields}


def refused(code):
    return {"ok": False, "error": code}


def only_item_a():
    """The list answer when the one item is a new one with the title `a`."""
    return ok(items=[{"item": 1, "title": "a", "state": "open", "priority": 3}])


def test_create_numbers_items_from_one(send):
    assert send("create", title="a") == ok(item=1)
    assert send("create", title="b") == ok(item=2)


def test_title_is_trimmed(send):
    send("create", title=" \t Paint the door \n ")
    assert send("show", item=1) == ok(
        item=1, title="Paint the door", state="open", priority=3, labels=[], assignee=None, blocked_by=[], parent=None, archived=False, estimate=0, sprint=None
    )


def test_title_may_be_longer_than_a_name(send):
    assert send("create", title="x" * 100) == ok(item=1)


@pytest.mark.parametrize("title", ["", "   ", "\t\n"])
def test_empty_title_is_refused_and_takes_no_number(send, title):
    assert send("create", title=title) == refused("bad_value")
    assert send("list") == ok(items=[])
    assert send("create", title="a") == ok(item=1)


def test_close_and_reopen(send):
    send("create", title="a")
    assert send("close", item=1) == ok()
    assert send("show", item=1)["state"] == "done"
    assert send("reopen", item=1) == ok()
    assert send("show", item=1)["state"] == "open"


def test_close_of_done_item_is_refused(send):
    send("create", title="a")
    send("close", item=1)
    assert send("close", item=1) == refused("wrong_state")
    assert send("show", item=1)["state"] == "done"


def test_reopen_of_open_item_is_refused(send):
    send("create", title="a")
    assert send("reopen", item=1) == refused("wrong_state")
    assert send("show", item=1)["state"] == "open"


def test_list_holds_all_items_in_order_of_number(send):
    assert send("list") == ok(items=[])
    send("create", title="a")
    send("create", title="b")
    send("close", item=1)
    assert send("list") == ok(items=[
        {"item": 1, "title": "a", "state": "done", "priority": 3},
        {"item": 2, "title": "b", "state": "open", "priority": 3},
    ])


@pytest.mark.parametrize("do", ["show", "close", "reopen"])
@pytest.mark.parametrize("number", [0, -1, 2])
def test_unknown_item(send, do, number):
    send("create", title="a")
    assert send(do, item=number) == refused("unknown_item")
    assert send("list") == only_item_a()


def test_unknown_command(send):
    assert send("delete", item=7) == refused("unknown_command")
    assert send("create", title="a") == ok(item=1)


def test_start_moves_open_item_to_doing(send):
    send("create", title="a")
    assert send("start", item=1) == ok()
    assert send("show", item=1) == ok(
        item=1, title="a", state="doing", priority=3, labels=[], assignee=None, blocked_by=[], parent=None, archived=False, estimate=0, sprint=None
    )


@pytest.mark.parametrize("before", [["start"], ["close"]])
def test_start_is_refused_unless_open(send, before):
    send("create", title="a")
    send(before[0], item=1)
    shown = send("show", item=1)
    assert send("start", item=1) == refused("wrong_state")
    assert send("show", item=1) == shown


def test_start_of_unknown_item(send):
    assert send("start", item=1) == refused("unknown_item")


def test_close_from_doing_and_reopen_to_open(send):
    send("create", title="a")
    send("start", item=1)
    assert send("reopen", item=1) == refused("wrong_state")
    assert send("close", item=1) == ok()
    assert send("show", item=1)["state"] == "done"
    send("reopen", item=1)
    assert send("show", item=1)["state"] == "open"


def create_one_in_each_state(send):
    for title in ["a", "b", "c", "d"]:
        send("create", title=title)
    send("start", item=2)
    send("close", item=3)


def numbers(answer):
    return [entry["item"] for entry in answer["items"]]


@pytest.mark.parametrize(
    "state, expected", [("open", [1, 4]), ("doing", [2]), ("done", [3])]
)
def test_list_by_state(send, state, expected):
    create_one_in_each_state(send)
    assert numbers(send("list", state=state)) == expected


@pytest.mark.parametrize("state", ["closed", "OPEN", "", None, 1, ["open"]])
def test_list_with_bad_state(send, state):
    assert send("list", state=state) == refused("bad_value")


@pytest.mark.parametrize(
    "first, expected",
    [(1, [1]), (2, [1, 2]), (2.0, [1, 2]), (4, [1, 2, 3, 4]), (99, [1, 2, 3, 4])],
)
def test_list_first(send, first, expected):
    create_one_in_each_state(send)
    assert numbers(send("list", first=first)) == expected


def test_list_first_applies_after_state(send):
    create_one_in_each_state(send)
    assert numbers(send("list", state="open", first=1)) == [1]
    assert numbers(send("list", state="done", first=2)) == [3]


@pytest.mark.parametrize(
    "first", [0, -1, 1.5, "1", True, None, [1], float("inf"), float("nan")]
)
def test_list_with_bad_first(send, first):
    assert send("list", first=first) == refused("bad_value")


def test_first_is_ignored_by_other_commands(send):
    assert send("create", title="a", first=0) == ok(item=1)
    assert send("show", item=1, first=0)["ok"]


def test_set_priority_answers_the_value_before(send):
    send("create", title="a")
    assert send("set_priority", item=1, priority=2) == ok(before=3)
    assert send("set_priority", item=1, priority=5.0) == ok(before=2)
    assert send("set_priority", item=1, priority=5) == ok(before=5)
    assert send("show", item=1)["priority"] == 5


@pytest.mark.parametrize("priority", [1, 5])
def test_set_priority_on_a_done_item(send, priority):
    send("create", title="a")
    send("close", item=1)
    assert send("set_priority", item=1, priority=priority) == ok(before=3)
    assert send("show", item=1) == ok(
        item=1, title="a", state="done", priority=priority, labels=[], assignee=None, blocked_by=[], parent=None, archived=False, estimate=0, sprint=None
    )


@pytest.mark.parametrize(
    "priority", [0, 6, -1, 2.5, "2", True, None, [2], float("inf"), float("nan")]
)
def test_set_bad_priority_changes_nothing(send, priority):
    send("create", title="a")
    assert send("set_priority", item=1, priority=priority) == refused("bad_value")
    assert send("show", item=1)["priority"] == 3


def test_set_priority_of_unknown_item(send):
    assert send("set_priority", item=1, priority=2) == refused("unknown_item")


def test_bad_priority_comes_before_unknown_item(send):
    assert send("set_priority", item=1, priority=9) == refused("bad_value")


def test_list_is_sorted_by_priority_then_number(send):
    for title in ["a", "b", "c", "d"]:
        send("create", title=title)
    send("set_priority", item=4, priority=5)
    send("set_priority", item=1, priority=1)
    assert numbers(send("list")) == [4, 2, 3, 1]
    assert send("list", first=1) == ok(items=[
        {"item": 4, "title": "d", "state": "open", "priority": 5}
    ])
    send("close", item=4)
    assert numbers(send("list", state="open", first=2)) == [2, 3]


def change(field, old, new, by=None):
    return {"field": field, "from": old, "to": new, "by": by}


def test_new_item_has_empty_journal(send):
    send("create", title="a")
    assert send("journal", item=1) == ok(entries=[])


def test_journal_begins_with_the_last_change(send):
    send("create", title="a")
    send("start", item=1)
    send("set_priority", item=1, priority=1)
    send("close", item=1)
    send("reopen", item=1)
    assert send("journal", item=1) == ok(entries=[
        change("state", "done", "open"),
        change("state", "doing", "done"),
        change("priority", 3, 1),
        change("state", "open", "doing"),
    ])
    assert send("journal", item=1, first=2) == ok(entries=[
        change("state", "done", "open"),
        change("state", "doing", "done"),
    ])


def test_journals_are_kept_per_item(send):
    send("create", title="a")
    send("create", title="b")
    send("start", item=2)
    assert send("journal", item=1) == ok(entries=[])
    assert send("journal", item=2) == ok(entries=[change("state", "open", "doing")])


def test_same_value_and_refused_commands_write_nothing(send):
    send("create", title="a")
    send("set_priority", item=1, priority=3)
    send("set_priority", item=1, priority=9)
    send("reopen", item=1)
    send("show", item=1)
    send("list")
    assert send("journal", item=1) == ok(entries=[])


@pytest.mark.parametrize("fields, code", [
    ({"item": 1}, "unknown_item"),
    ({"item": 1, "first": 0}, "bad_value"),
])
def test_refused_journal(send, fields, code):
    assert send("journal", **fields) == refused(code)


def test_any_command_is_journaled_by_its_net_changes_in_field_order():
    tracker = Tracker()

    def rework(command):
        item = tracker._items[1]
        item.title, item.priority = "b", 1
        item.state = "done"
        item.state = "open"
        return {}

    tracker._commands["rework"] = rework
    tracker.answer({"do": "create", "title": "a"})
    tracker.answer({"do": "start", "item": 1})
    tracker.answer({"do": "rework"})
    assert tracker.answer({"do": "journal", "item": 1}) == ok(entries=[
        change("priority", 3, 1),
        change("state", "doing", "open"),
        change("title", "a", "b"),
        change("state", "open", "doing"),
    ])


@pytest.mark.parametrize("before", [[], ["start"], ["close"]])
def test_edit_changes_the_title_in_any_state(send, before):
    send("create", title="a")
    for do in before:
        send(do, item=1)
    assert send("edit", item=1, title="  Paint both doors\n") == ok()
    assert send("show", item=1)["title"] == "Paint both doors"
    assert send("journal", item=1, first=1) == ok(
        entries=[change("title", "a", "Paint both doors")]
    )


def test_edit_to_a_long_or_the_same_title(send):
    send("create", title="a")
    assert send("edit", item=1, title=" a ") == ok()
    assert send("journal", item=1) == ok(entries=[])
    assert send("edit", item=1, title="x" * 100) == ok()


def test_labels_are_trimmed_lowered_and_sorted(send):
    send("create", title="a")
    assert send("add_label", item=1, label=" Outside\t") == ok()
    assert send("add_label", item=1, label="DOOR") == ok()
    assert send("show", item=1)["labels"] == ["door", "outside"]
    assert send("remove_label", item=1, label=" OutSide ") == ok()
    assert send("show", item=1)["labels"] == ["door"]
    assert send("journal", item=1) == ok(entries=[
        change("labels", ["door", "outside"], ["door"]),
        change("labels", ["outside"], ["door", "outside"]),
        change("labels", [], ["outside"]),
    ])


def test_adding_a_present_or_removing_an_absent_label_changes_nothing(send):
    send("create", title="a")
    send("add_label", item=1, label="door")
    assert send("add_label", item=1, label="Door ") == ok()
    assert send("remove_label", item=1, label="window") == ok()
    assert send("remove_label", item=1, label="x" * 13) == ok()
    assert send("show", item=1)["labels"] == ["door"]
    assert len(send("journal", item=1)["entries"]) == 1


def test_added_label_has_at_most_twelve_characters(send):
    send("create", title="a")
    assert send("add_label", item=1, label="x" * 13) == refused("bad_value")
    assert send("add_label", item=1, label=f"  {'x' * 12}  ") == ok()
    assert send("show", item=1)["labels"] == ["x" * 12]


@pytest.mark.parametrize("do, fields", [
    ("edit", {"title": " \t"}),
    ("add_label", {"label": " \n"}),
    ("remove_label", {"label": ""}),
])
def test_empty_value_is_bad_and_comes_before_unknown_item(send, do, fields):
    assert send(do, item=1, **fields) == refused("bad_value")
    send("create", title="a")
    shown = send("show", item=1)
    assert send(do, item=1, **fields) == refused("bad_value")
    assert send("show", item=1) == shown


@pytest.mark.parametrize("do, fields", [
    ("edit", {"title": "b"}),
    ("add_label", {"label": "door"}),
    ("remove_label", {"label": "door"}),
])
def test_edit_and_labels_of_unknown_item(send, do, fields):
    assert send(do, item=1, **fields) == refused("unknown_item")


def test_lists_of_items_do_not_show_labels(send):
    send("create", title="a")
    send("add_label", item=1, label="door")
    assert send("list") == only_item_a()


def test_add_user_refuses_a_name_in_use(send):
    assert send("add_user", user="ann") == ok()
    assert send("add_user", user=" ann ") == refused("exists")
    assert send("add_user", user="Ann") == ok()


@pytest.mark.parametrize("name", ["", "  ", "x" * 13])
def test_add_user_with_bad_name(send, name):
    assert send("add_user", user=name) == refused("bad_value")


def test_user_name_is_trimmed_and_at_most_twelve_characters(send):
    send("create", title="a")
    assert send("add_user", user=f" {'x' * 12} ") == ok()
    assert send("assign", item=1, user="x" * 12) == ok()


@pytest.mark.parametrize("before", [[], ["start"], ["close"]])
def test_assign_and_unassign_in_any_state(send, before):
    send("create", title="a")
    send("add_user", user="ann")
    for do in before:
        send(do, item=1)
    assert send("show", item=1)["assignee"] is None
    assert send("assign", item=1, user=" ann ") == ok()
    assert send("show", item=1)["assignee"] == "ann"
    assert send("assign", item=1, user="ann") == ok()
    assert send("assign", item=1, user=None) == ok()
    assert send("show", item=1)["assignee"] is None
    assert send("journal", item=1, first=2) == ok(entries=[
        change("assignee", "ann", None),
        change("assignee", None, "ann"),
    ])


@pytest.mark.parametrize("name", ["bob", "Ann", "", "x" * 13])
def test_assign_of_unknown_user_changes_nothing(send, name):
    send("create", title="a")
    send("add_user", user="ann")
    send("assign", item=1, user="ann")
    assert send("assign", item=1, user=name) == refused("unknown_user")
    assert send("show", item=1)["assignee"] == "ann"
    assert len(send("journal", item=1)["entries"]) == 1


@pytest.mark.parametrize("user", ["bob", None])
def test_unknown_item_comes_before_unknown_user(send, user):
    assert send("assign", item=1, user=user) == refused("unknown_item")


def create_items(send, count):
    for _ in range(count):
        send("create", title="a")


def test_block_and_unblock_keep_a_sorted_list(send):
    create_items(send, 3)
    assert send("block", item=1, blocker=3) == ok()
    assert send("block", item=1, blocker=2.0) == ok()
    assert send("block", item=1, blocker=3) == ok()
    assert send("show", item=1)["blocked_by"] == [2, 3]
    assert send("unblock", item=1, blocker=3) == ok()
    assert send("unblock", item=1, blocker=3) == ok()
    assert send("show", item=1)["blocked_by"] == [2]
    assert send("journal", item=1) == ok(entries=[
        change("blocked_by", [2, 3], [2]),
        change("blocked_by", [3], [2, 3]),
        change("blocked_by", [], [3]),
    ])
    assert send("journal", item=2) == ok(entries=[])


@pytest.mark.parametrize("do", ["block", "unblock"])
@pytest.mark.parametrize("item, by", [(1, 2), (2, 1), (2, 2)])
def test_block_and_unblock_of_unknown_item(send, do, item, by):
    create_items(send, 1)
    assert send(do, item=item, blocker=by) == refused("unknown_item")
    assert send("show", item=1)["blocked_by"] == []


def test_done_item_gets_no_new_blocker(send):
    create_items(send, 3)
    send("block", item=1, blocker=2)
    send("close", item=2)
    send("close", item=1)
    assert send("block", item=1, blocker=3) == refused("wrong_state")
    assert send("block", item=1, blocker=1) == refused("wrong_state")
    assert send("block", item=1, blocker=2) == ok()
    assert send("show", item=1)["blocked_by"] == [2]
    assert send("unblock", item=1, blocker=2) == ok()


@pytest.mark.parametrize("item, by", [(1, 1), (2, 1), (3, 1)])
def test_no_item_waits_for_itself(send, item, by):
    create_items(send, 3)
    send("block", item=1, blocker=2)
    send("block", item=2, blocker=3)
    shown = send("show", item=item)
    assert send("block", item=item, blocker=by) == refused("cycle")
    assert send("show", item=item) == shown


def test_cycle_over_a_done_item_is_refused(send):
    create_items(send, 2)
    send("block", item=1, blocker=2)
    send("close", item=2)
    assert send("block", item=2, blocker=1) == refused("wrong_state")
    send("reopen", item=2)
    assert send("block", item=2, blocker=1) == refused("cycle")


def test_priorities_are_listed_from_five_down_to_one(send):
    create_items(send, 5)
    for number, priority in enumerate([2, 5, 1, 4, 3], start=1):
        send("set_priority", item=number, priority=priority)
    assert [entry["priority"] for entry in send("list")["items"]] == [5, 4, 3, 2, 1]


@pytest.mark.parametrize("by_bulk", [False, True])
def test_blocked_item_can_be_doing_but_not_done(send, by_bulk):
    create_items(send, 2)
    send("block", item=1, blocker=2)
    start = bulk(send, [1], "start") if by_bulk else send("start", item=1)
    assert start == ok()
    assert send("show", item=1)["state"] == "doing"
    assert send("close", item=1) == refused("blocked")


def test_blocked_item_waits_until_all_blockers_are_done(send):
    create_items(send, 3)
    send("block", item=1, blocker=2)
    send("block", item=1, blocker=3)
    send("close", item=2)
    assert send("close", item=1) == refused("blocked")
    assert send("show", item=1)["state"] == "open"
    send("close", item=3)
    assert send("close", item=1) == ok()


def test_unblock_frees_an_item(send):
    create_items(send, 2)
    send("block", item=1, blocker=2)
    send("unblock", item=1, blocker=2)
    assert send("close", item=1) == ok()


def test_doing_item_can_be_blocked_and_then_not_closed(send):
    create_items(send, 2)
    send("start", item=1)
    assert send("block", item=1, blocker=2) == ok()
    assert send("close", item=1) == refused("blocked")
    assert send("start", item=1) == refused("wrong_state")
    assert send("show", item=1)["state"] == "doing"


def test_only_direct_blockers_count_and_reopen_is_allowed(send):
    create_items(send, 3)
    send("block", item=1, blocker=2)
    send("block", item=2, blocker=3)
    send("close", item=3)
    send("close", item=2)
    send("reopen", item=3)
    assert send("close", item=1) == ok()
    send("reopen", item=2)
    assert send("reopen", item=1) == ok()
    assert send("close", item=1) == refused("blocked")


def states(send, count):
    return [send("show", item=number)["state"] for number in range(1, count + 1)]


def create_chain(send, count):
    """Create items where each is a part of the one before it."""
    send("create", title="a")
    for number in range(1, count):
        send("create", title="a", parent=number)


def close_from_the_bottom(send, count):
    for number in range(count, 0, -1):
        assert send("close", item=number) == ok()


def assert_all_reopened(send):
    """Check that three items are open and the first one was just reopened."""
    assert states(send, 3) == ["open", "open", "open"]
    assert send("journal", item=1, first=1) == ok(
        entries=[change("state", "done", "open")]
    )


def test_set_parent_answers_the_parent_before(send):
    create_items(send, 3)
    assert send("show", item=2)["parent"] is None
    assert send("set_parent", item=2, parent=1.0) == ok(before=None)
    assert send("set_parent", item=2, parent=1) == ok(before=1)
    assert send("set_parent", item=2, parent=3) == ok(before=1)
    assert send("set_parent", item=2, parent=None) == ok(before=3)
    assert send("journal", item=2) == ok(entries=[
        change("parent", 3, None),
        change("parent", 1, 3),
        change("parent", None, 1),
    ])


def test_create_with_parent(send):
    create_items(send, 1)
    assert send("create", title="b", parent=1) == ok(item=2)
    assert send("show", item=2)["parent"] == 1
    assert send("create", title="c", parent=None) == ok(item=3)
    assert send("journal", item=2) == ok(entries=[])


@pytest.mark.parametrize("parent", [0, 2])
def test_create_with_unknown_parent_takes_no_number(send, parent):
    create_items(send, 1)
    assert send("create", title="b", parent=parent) == refused("unknown_item")
    assert send("create", title=" ", parent=parent) == refused("bad_value")
    assert send("create", title="b") == ok(item=2)


@pytest.mark.parametrize("item, parent", [(2, 1), (1, 2), (2, None)])
def test_set_parent_of_unknown_item(send, item, parent):
    create_items(send, 1)
    assert send("set_parent", item=item, parent=parent) == refused("unknown_item")


@pytest.mark.parametrize("item, parent", [(1, 1), (1, 2), (1, 3)])
def test_no_item_is_a_part_of_itself(send, item, parent):
    create_chain(send, 3)
    assert send("set_parent", item=item, parent=parent) == refused("cycle")
    assert send("show", item=item)["parent"] is None


@pytest.mark.parametrize("before", [[], ["start"]])
def test_item_with_open_part_cannot_be_closed(send, before):
    create_chain(send, 2)
    for do in before:
        send(do, item=2)
    assert send("close", item=1) == refused("open_parts")
    close_from_the_bottom(send, 2)


def test_blocked_comes_before_open_parts(send):
    create_chain(send, 2)
    send("create", title="c")
    send("block", item=1, blocker=3)
    assert send("close", item=1) == refused("blocked")
    send("close", item=3)
    assert send("close", item=1) == refused("open_parts")


def test_reopening_a_part_opens_everything_above(send):
    create_chain(send, 3)
    close_from_the_bottom(send, 3)
    assert send("reopen", item=3) == ok()
    assert_all_reopened(send)


@pytest.mark.parametrize("do, fields", [
    ("create", {"title": "b", "parent": 2}),
    ("set_parent", {"item": 3, "parent": 2}),
])
def test_new_open_part_of_done_item_opens_everything_above(send, do, fields):
    create_chain(send, 2)
    close_from_the_bottom(send, 2)
    if do == "set_parent":
        send("create", title="c")
    assert send(do, **fields)["ok"]
    assert_all_reopened(send)


def test_doing_item_above_a_reopened_one_becomes_open(send):
    create_chain(send, 3)
    send("start", item=1)
    send("close", item=3)
    send("close", item=2)
    send("reopen", item=3)
    assert states(send, 3) == ["open", "open", "open"]


def test_open_part_leaves_a_doing_item_doing(send):
    create_items(send, 1)
    send("start", item=1)
    send("create", title="b", parent=1)
    assert states(send, 2) == ["doing", "open"]


def test_done_part_leaves_a_done_item_done(send):
    create_items(send, 2)
    close_from_the_bottom(send, 2)
    send("set_parent", item=2, parent=1)
    assert states(send, 2) == ["done", "done"]


def test_commands_added_later_reopen_too():
    tracker = Tracker()

    def undo(command):
        tracker._items[2].state = "doing"
        return {}

    tracker._commands["undo"] = undo
    tracker.answer({"do": "create", "title": "a"})
    tracker.answer({"do": "create", "title": "b", "parent": 1})
    tracker.answer({"do": "close", "item": 2})
    tracker.answer({"do": "close", "item": 1})
    tracker.answer({"do": "undo"})
    assert tracker.answer({"do": "show", "item": 1})["state"] == "open"


def create_items_to_search(send):
    send("add_user", user="ann")
    send("create", title="Paint the DOOR")
    send("create", title="Doorbell")
    send("create", title="Mow the lawn")
    send("add_label", item=1, label="outside")
    send("add_label", item=3, label="outside")
    send("assign", item=1, user="ann")
    send("close", item=3)


@pytest.mark.parametrize("conditions, expected", [
    ({}, [1, 2, 3]),
    ({"text": "door"}, [1, 2]),
    ({"text": "oRbE"}, [2]),
    ({"text": " door"}, [1]),
    ({"text": ""}, [1, 2, 3]),
    ({"text": "window"}, []),
    ({"label": " OutSide "}, [1, 3]),
    ({"label": "out"}, []),
    ({"label": "much-longer-than-a-name"}, []),
    ({"state": "done"}, [3]),
    ({"assignee": " ann "}, [1]),
    ({"assignee": None}, [2, 3]),
    ({"text": "door", "label": "outside", "state": "open", "assignee": "ann"}, [1]),
    ({"text": "door", "assignee": None}, [2]),
    ({"label": "outside", "state": "open"}, [1]),
    ({"first": 2}, [1, 2]),
    ({"label": "outside", "first": 1}, [1]),
    ({"state": "done", "first": 1}, [3]),
])
def test_search(send, conditions, expected):
    create_items_to_search(send)
    assert numbers(send("search", **conditions)) == expected


def test_search_answers_a_sorted_list_of_items(send):
    create_items(send, 2)
    send("set_priority", item=2, priority=5)
    assert send("search") == send("list")
    assert numbers(send("search", first=1)) == [2]


@pytest.mark.parametrize("conditions", [
    {"state": "closed"},
    {"state": None},
    {"label": "  "},
    {"first": 0},
])
def test_search_with_bad_value_comes_before_unknown_user(send, conditions):
    assert send("search", **conditions) == refused("bad_value")
    assert send("search", assignee="bob", **conditions) == refused("bad_value")


@pytest.mark.parametrize("name", ["bob", "Ann", "", "much-longer-than-a-name"])
def test_search_for_unknown_user(send, name):
    send("add_user", user="ann")
    assert send("search", assignee=name) == refused("unknown_user")


def archived_item(send):
    """Create the done and archived item 1 and the open item 2."""
    create_items(send, 2)
    send("close", item=1)
    assert send("archive", item=1) == ok()


def test_archive_and_unarchive(send):
    archived_item(send)
    assert send("show", item=1)["archived"] is True
    assert send("unarchive", item=1) == ok()
    assert send("show", item=1)["archived"] is False
    assert numbers(send("list")) == [1, 2]
    assert send("journal", item=1) == ok(entries=[
        change("archived", True, False),
        change("archived", False, True),
        change("state", "open", "done"),
    ])


@pytest.mark.parametrize("do, fields, code", [
    ("archive", {"item": 2}, "wrong_state"),
    ("unarchive", {"item": 2}, "wrong_state"),
    ("archive", {"item": 3}, "unknown_item"),
    ("unarchive", {"item": 3}, "unknown_item"),
])
def test_refused_archive_and_unarchive(send, do, fields, code):
    create_items(send, 2)
    assert send(do, **fields) == refused(code)


@pytest.mark.parametrize("conditions", [{}, {"state": "done"}, {"text": ""}, {"first": 1}])
@pytest.mark.parametrize("do", ["list", "search"])
def test_archived_item_is_in_no_list(send, do, conditions):
    archived_item(send)
    expected = [] if "state" in conditions else [2]
    assert numbers(send(do, **conditions)) == expected


@pytest.mark.parametrize("do, fields", [
    ("archive", {"item": 1}),
    ("start", {"item": 1}),
    ("close", {"item": 1}),
    ("reopen", {"item": 1}),
    ("set_priority", {"item": 1, "priority": 3}),
    ("edit", {"item": 1, "title": "new"}),
    ("add_label", {"item": 1, "label": "x"}),
    ("remove_label", {"item": 1, "label": "x"}),
    ("assign", {"item": 1, "user": None}),
    ("block", {"item": 1, "blocker": 2}),
    ("block", {"item": 2, "blocker": 1}),
    ("unblock", {"item": 1, "blocker": 2}),
    ("unblock", {"item": 2, "blocker": 1}),
    ("set_parent", {"item": 1, "parent": None}),
    ("set_parent", {"item": 2, "parent": 1}),
    ("create", {"title": "c", "parent": 1}),
    ("set_estimate", {"item": 1, "hours": 0}),
])
def test_command_naming_an_archived_item_is_refused(send, do, fields):
    archived_item(send)
    before = send("show", item=1), send("show", item=2), send("journal", item=1)
    assert send(do, **fields) == refused("archived")
    after = send("show", item=1), send("show", item=2), send("journal", item=1)
    assert after == before
    assert send("create", title="c") == ok(item=3)


@pytest.mark.parametrize("do, fields, code", [
    ("block", {"item": 1, "blocker": 9}, "unknown_item"),
    ("set_parent", {"item": 1, "parent": 9}, "unknown_item"),
    ("assign", {"item": 1, "user": "bob"}, "unknown_user"),
    ("edit", {"item": 1, "title": " "}, "bad_value"),
    ("set_parent", {"item": 1, "parent": 1}, "archived"),
    ("block", {"item": 1, "blocker": 1}, "archived"),
])
def test_place_of_archived_in_the_error_order(send, do, fields, code):
    archived_item(send)
    assert send(do, **fields) == refused(code)


def archived_above_a_chain(send):
    """Create the done chain 1 - 2 - 3 with item 1 archived, and the open item 4."""
    create_chain(send, 3)
    close_from_the_bottom(send, 3)
    send("create", title="free")
    send("archive", item=1)


@pytest.mark.parametrize("do, fields", [
    ("reopen", {"item": 2}),
    ("reopen", {"item": 3}),
    ("create", {"title": "c", "parent": 3}),
    ("set_parent", {"item": 4, "parent": 3}),
])
def test_command_that_would_open_an_archived_item_is_refused(send, do, fields):
    archived_above_a_chain(send)
    assert send(do, **fields) == refused("archived")
    assert states(send, 4) == ["done", "done", "done", "open"]
    assert send("show", item=4)["parent"] is None


def test_below_an_archived_item_what_leaves_it_alone_is_accepted(send):
    archived_above_a_chain(send)
    assert send("start", item=2) == refused("wrong_state")
    assert send("set_parent", item=3, parent=2) == ok(before=2)
    assert send("set_parent", item=2, parent=None) == ok(before=1)
    assert send("reopen", item=3) == ok()


def test_archived_item_counts_as_done(send):
    create_items(send, 2)
    send("block", item=2, blocker=1)
    send("set_parent", item=1, parent=2)
    send("close", item=1)
    send("archive", item=1)
    assert send("close", item=2) == ok()
    assert send("show", item=2)["blocked_by"] == [1]


def test_set_estimate_answers_the_value_before_and_is_journaled(send):
    send("create", title="a")
    assert send("set_estimate", item=1, hours=5) == ok(before=0)
    assert send("set_estimate", item=1, hours=5) == ok(before=5)
    assert send("set_estimate", item=1, hours=0.0) == ok(before=5)
    assert send("show", item=1)["estimate"] == 0
    assert send("journal", item=1) == ok(
        entries=[change("estimate", 5, 0), change("estimate", 0, 5)]
    )


def test_set_estimate_on_a_done_item(send):
    send("create", title="a")
    send("close", item=1)
    assert send("set_estimate", item=1, hours=3) == ok(before=0)
    assert send("show", item=1)["estimate"] == 3


@pytest.mark.parametrize("hours", [-1, 1.5, "5", True, None])
def test_bad_estimate_comes_before_unknown_item(send, hours):
    send("create", title="a")
    assert send("set_estimate", item=1, hours=hours) == refused("bad_value")
    assert send("set_estimate", item=9, hours=hours) == refused("bad_value")
    assert send("show", item=1)["estimate"] == 0


def test_estimate_of_unknown_item(send):
    assert send("set_estimate", item=1, hours=1) == refused("unknown_item")


def create_estimated(send, *assigned_hours):
    """Create the users ann and bob and one item for each (user, hours)."""
    send("add_user", user="ann")
    send("add_user", user="bob")
    for number, (user, hours) in enumerate(assigned_hours, start=1):
        send("create", title="a")
        send("assign", item=number, user=user)
        send("set_estimate", item=number, hours=hours)


def test_load_sums_hours_and_rounds_the_share_down(send):
    create_estimated(send, ("ann", 2), ("ann", 0), ("bob", 0), (None, 1))
    assert send("load", user=" ann ") == ok(hours=2, count=2, share=66)
    assert send("load", user="bob") == ok(hours=0, count=1, share=0)


def test_load_leaves_out_done_and_archived_items(send):
    create_estimated(send, ("ann", 5), ("ann", 3), ("bob", 5), ("ann", 7))
    send("close", item=2)
    send("close", item=4)
    send("archive", item=4)
    assert send("load", user="ann") == ok(hours=5, count=1, share=50)
    send("reopen", item=2)
    assert send("load", user="ann") == ok(hours=8, count=2, share=61)


def test_load_share_is_full_when_there_are_no_hours(send):
    create_estimated(send, ("ann", 4))
    send("close", item=1)
    assert send("load", user="ann") == ok(hours=0, count=0, share=100)
    assert send("load", user="bob") == ok(hours=0, count=0, share=100)


@pytest.mark.parametrize("user", ["eve", "", None])
def test_load_of_unknown_user(send, user):
    assert send("load", user=user) == refused("unknown_user")


def users(send):
    """Create the member `mem`, the guest `gus` and the item 1."""
    send("add_user", user="mem")
    send("add_user", user="gus")
    send("set_role", user="gus", role="guest")
    send("create", title="a")


def protected(send):
    users(send)
    assert send("protect", on=True) == ok()


def test_set_role_answers_the_role_before(send):
    send("add_user", user="ann")
    assert send("set_role", user=" ann ", role="guest") == ok(before="member")
    assert send("set_role", user="ann", role="guest") == ok(before="guest")
    assert send("set_role", user="ann", role="member") == ok(before="guest")


@pytest.mark.parametrize("user, role, code", [
    ("mem", "admin", "bad_value"),
    ("mem", None, "bad_value"),
    ("bob", "Guest", "bad_value"),
    ("bob", "guest", "unknown_user"),
    (None, "guest", "unknown_user"),
])
def test_refused_set_role(send, user, role, code):
    users(send)
    assert send("set_role", user=user, role=role) == refused(code)


CHANGING = [
    ("start", {"item": 1}),
    ("close", {"item": 9}),
    ("reopen", {"item": 1}),
    ("set_priority", {"item": 1, "priority": 9}),
    ("edit", {"item": 1, "title": " "}),
    ("add_label", {"item": 1, "label": "x"}),
    ("remove_label", {"item": 1, "label": "x"}),
    ("add_user", {"user": "new"}),
    ("set_role", {"user": "gus", "role": "member"}),
    ("protect", {"on": False}),
    ("assign", {"item": 1, "user": None}),
    ("block", {"item": 1, "blocker": 1}),
    ("unblock", {"item": 1, "blocker": 1}),
    ("set_parent", {"item": 1, "parent": None}),
    ("archive", {"item": 1}),
    ("unarchive", {"item": 1}),
    ("set_estimate", {"item": 1, "hours": 1}),
]


@pytest.mark.parametrize("do, fields", CHANGING)
@pytest.mark.parametrize("giver", [{}, {"by": None}, {"by": "gus"}, {"by": "bob"}])
def test_protection_lets_only_members_change(send, do, fields, giver):
    protected(send)
    before = send("show", item=1)
    assert send(do, **fields, **giver) == refused("not_allowed")
    assert send("show", item=1) == before
    assert send("start", item=1, by="mem") == ok()


@pytest.mark.parametrize("giver", ["mem", " gus "])
def test_protection_lets_members_and_guests_create(send, giver):
    protected(send)
    assert send("create", title="b", by=giver) == ok(item=2)


@pytest.mark.parametrize("giver", [{}, {"by": "bob"}])
def test_protection_refuses_create_by_no_user(send, giver):
    protected(send)
    assert send("create", title=" ", **giver) == refused("not_allowed")
    assert send("create", title="b", by="mem") == ok(item=2)


@pytest.mark.parametrize("do, fields", [
    ("show", {"item": 1}),
    ("list", {}),
    ("journal", {"item": 1}),
    ("search", {}),
    ("load", {"user": "mem"}),
])
def test_protection_leaves_reading_alone(send, do, fields):
    protected(send)
    assert send(do, **fields)["ok"]
    assert send(do, **fields, by="gus")["ok"]
    assert send(do, **fields, by="bob") == refused("unknown_user")


def test_protection_can_be_switched_off(send):
    protected(send)
    assert send("protect", on=False, by="mem") == ok()
    assert send("start", item=1) == ok()


def test_unknown_command_comes_before_not_allowed(send):
    protected(send)
    assert send("delete") == refused("unknown_command")


@pytest.mark.parametrize("do, fields, code", [
    ("edit", {"item": 1, "title": " "}, "bad_value"),
    ("start", {"item": 9}, "unknown_item"),
    ("start", {"item": 1}, "unknown_user"),
    ("reopen", {"item": 1}, "unknown_user"),
    ("add_user", {"user": "mem"}, "unknown_user"),
    ("add_user", {"user": "new"}, "unknown_user"),
    ("unarchive", {"item": 1}, "unknown_user"),
    ("create", {"title": "b"}, "unknown_user"),
    ("set_role", {"user": "gus", "role": "member"}, "unknown_user"),
    ("protect", {"on": True}, "unknown_user"),
])
def test_unknown_giver_without_protection(send, do, fields, code):
    users(send)
    before = send("show", item=1), send("journal", item=1), send("list")
    assert send(do, **fields, by="bob") == refused(code)
    assert (send("show", item=1), send("journal", item=1), send("list")) == before
    assert send("set_role", user="gus", role="guest") == ok(before="guest")
    assert send("add_user", user="new") == ok()
    assert send("start", item=1) == ok()


def test_journal_names_who_caused_each_change(send):
    users(send)
    send("close", item=1, by=" gus ")
    send("create", title="part", parent=1, by="mem")
    send("start", item=1)
    assert send("journal", item=1) == ok(entries=[
        change("state", "open", "doing"),
        change("state", "done", "open", by="mem"),
        change("state", "open", "done", by="gus"),
    ])


def assigned_items(send, count, user="ann"):
    send("add_user", user=user)
    for number in range(1, count + 1):
        send("create", title="a")
        send("assign", item=number, user=user)


def test_set_limit_answers_the_limit_before(send):
    send("add_user", user="ann")
    assert send("set_limit", user=" ann ", limit=2.0) == ok(before=None)
    assert send("set_limit", user="ann", limit=None) == ok(before=2)
    assert send("set_limit", user="ann", limit=0) == ok(before=None)


@pytest.mark.parametrize(
    "user, limit, code",
    [
        ("ann", -1, "bad_value"),
        ("ann", 1.5, "bad_value"),
        ("ann", "1", "bad_value"),
        ("ann", True, "bad_value"),
        ("bob", -1, "bad_value"),
        ("bob", 1, "unknown_user"),
        (None, 1, "unknown_user"),
    ],
)
def test_refused_set_limit(send, user, limit, code):
    send("add_user", user="ann")
    assert send("set_limit", user=user, limit=limit) == refused(code)
    assert send("set_limit", user="ann", limit=1) == ok(before=None)


def test_start_above_the_limit_is_refused(send):
    assigned_items(send, 2)
    send("set_limit", user="ann", limit=1)
    assert send("start", item=1) == ok()
    assert send("start", item=2) == refused("too_much_work")
    assert send("show", item=2)["state"] == "open"
    send("close", item=1)
    assert send("start", item=2) == ok()


def test_items_without_assignee_are_not_limited(send):
    send("add_user", user="ann")
    send("set_limit", user="ann", limit=0)
    send("create", title="a")
    assert send("start", item=1) == ok()


def test_assigning_a_doing_item_is_limited(send):
    assigned_items(send, 1)
    send("add_user", user="bob")
    send("set_limit", user="bob", limit=0)
    send("start", item=1)
    assert send("assign", item=1, user="bob") == refused("too_much_work")
    assert send("show", item=1)["assignee"] == "ann"
    assert send("assign", item=1, user=None) == ok()


def test_open_item_can_be_assigned_to_a_full_user(send):
    send("add_user", user="ann")
    send("set_limit", user="ann", limit=0)
    send("create", title="a")
    assert send("assign", item=1, user="ann") == ok()


def test_lower_limit_changes_no_item_and_allows_what_raises_nothing(send):
    assigned_items(send, 2)
    send("start", item=1)
    send("start", item=2)
    assert send("set_limit", user="ann", limit=0) == ok(before=None)
    assert send("show", item=2)["state"] == "doing"
    assert send("assign", item=1, user="ann") == ok()
    assert send("close", item=1) == ok()


@pytest.mark.parametrize(
    "do, fields, code",
    [
        ("start", {"item": 2}, "too_much_work"),
        ("start", {"item": 2, "by": "eve"}, "unknown_user"),
        ("start", {"item": 3}, "too_much_work"),
        ("start", {"item": 3, "by": "eve"}, "unknown_user"),
    ],
)
def test_place_of_too_much_work_in_the_error_order(send, do, fields, code):
    assigned_items(send, 3)
    send("block", item=2, blocker=1)
    send("set_limit", user="ann", limit=0)
    assert send(do, **fields) == refused(code)


def test_set_limit_is_protected(send):
    send("add_user", user="ann")
    send("set_role", user="ann", role="guest")
    send("protect", on=True)
    assert send("set_limit", user="ann", limit=1, by="ann") == refused("not_allowed")


def merge_items(send, count=4):
    for number in range(count):
        send("create", title=f"t{number}")


def shown(send, field, *numbers):
    return [send("show", item=number)[field] for number in numbers]


def test_merge_moves_labels_parts_and_waiting_items(send):
    merge_items(send, 6)
    send("add_label", item=1, label="b")
    send("add_label", item=1, label="a")
    send("add_label", item=2, label="c")
    send("add_label", item=2, label="a")
    send("set_parent", item=3, parent=1)
    send("block", item=4, blocker=1)
    send("block", item=5, blocker=1)
    send("block", item=5, blocker=2)
    send("block", item=1, blocker=6)
    assert send("merge", item=1, into=2) == ok()
    assert shown(send, "labels", 1, 2) == [["a", "b"], ["a", "b", "c"]]
    assert shown(send, "parent", 3) == [2]
    assert shown(send, "blocked_by", 1, 2, 4, 5) == [[], [], [2], [2]]
    assert shown(send, "state", 1, 2) == ["done", "open"]


def test_merge_is_journaled_with_the_giver(send):
    merge_items(send, 3)
    send("add_user", user="ann")
    send("block", item=3, blocker=1)
    send("merge", item=1, into=2, by="ann")
    assert send("journal", item=1)["entries"] == [
        {"field": "state", "from": "open", "to": "done", "by": "ann"}
    ]
    assert send("journal", item=3, first=1)["entries"] == [
        {"field": "blocked_by", "from": [1], "to": [2], "by": "ann"}
    ]


def test_merge_into_the_item_one_waits_for(send):
    merge_items(send, 2)
    send("block", item=1, blocker=2)
    assert send("merge", item=1, into=2) == ok()
    assert shown(send, "blocked_by", 1, 2) == [[], []]


@pytest.mark.parametrize("field, value", [("item", 9), ("into", 9)])
def test_merge_of_unknown_item(send, field, value):
    merge_items(send, 2)
    fields = {"item": 1, "into": 2, field: value}
    assert send("merge", **fields) == refused("unknown_item")


def test_merge_of_the_same_item_is_a_bad_value_before_unknown_item(send):
    assert send("merge", item=9, into=9) == refused("bad_value")


@pytest.mark.parametrize("done", [1, 2])
def test_merge_of_a_done_item(send, done):
    merge_items(send, 2)
    send("close", item=done)
    assert send("merge", item=1, into=2) == refused("wrong_state")


def test_merge_gives_no_done_item_a_new_blocker(send):
    done_item_waiting_for_the_first(send)
    send("add_label", item=1, label="x")
    assert send("merge", item=1, into=2) == refused("wrong_state")
    assert shown(send, "blocked_by", 3) == [[1]]
    assert shown(send, "labels", 2) == [[]]


def done_item_waiting_for_the_first(send, *also_for):
    """Item 3 is done and waits for item 1, which is open, and for `also_for`."""
    merge_items(send, 3)
    for blocker in (1, *also_for):
        send("block", item=3, blocker=blocker)
        send("close", item=blocker)
    send("close", item=3)
    for blocker in (1, *also_for):
        send("reopen", item=blocker)


def test_merge_with_done_item_waiting_for_both(send):
    done_item_waiting_for_the_first(send, 2)
    assert send("merge", item=1, into=2) == ok()
    assert shown(send, "blocked_by", 3) == [[2]]


@pytest.mark.parametrize("relation", ["waits", "part"])
@pytest.mark.parametrize("between", [False, True])
def test_merge_that_would_make_a_cycle(send, relation, between):
    merge_items(send, 3)
    chain = [2, 3, 1] if between else [2, 1]
    for lower, upper in zip(chain, chain[1:]):
        if relation == "waits":
            send("block", item=lower, blocker=upper)
        else:
            send("set_parent", item=lower, parent=upper)
    send("add_label", item=1, label="x")
    assert send("merge", item=1, into=2) == refused("cycle")
    assert shown(send, "labels", 2) == [[]]
    assert shown(send, "state", 1) == ["open"]


def test_merge_of_a_part_into_its_whole(send):
    merge_items(send, 3)
    send("set_parent", item=1, parent=2)
    send("set_parent", item=3, parent=1)
    assert send("merge", item=1, into=2) == ok()
    assert shown(send, "parent", 1, 3) == [2, 2]


@pytest.mark.parametrize("relation", ["named", "waits", "part"])
def test_merge_that_would_change_an_archived_item(send, relation):
    merge_items(send, 3)
    if relation == "waits":
        send("block", item=3, blocker=1)
        send("close", item=1)
    if relation == "part":
        send("set_parent", item=3, parent=1)
    send("close", item=3)
    send("archive", item=3)
    send("reopen", item=1)
    into = 3 if relation == "named" else 2
    assert send("merge", item=1, into=into) == refused("archived")


def test_merge_is_protected(send):
    merge_items(send, 2)
    send("add_user", user="gus")
    send("set_role", user="gus", role="guest")
    send("protect", on=True)
    assert send("merge", item=1, into=2, by="gus") == refused("not_allowed")


@pytest.mark.parametrize("into, code", [(9, "unknown_item"), (2, "unknown_user")])
def test_merge_by_unknown_user(send, into, code):
    merge_items(send, 2)
    assert send("merge", item=1, into=into, by="zed") == refused(code)
    assert shown(send, "state", 1) == ["open"]


def bulk(send, items, do, by=None, **fields):
    giver = {} if by is None else {"by": by}
    return send("bulk", items=items, change={"do": do, **fields}, **giver)


def refused_for(code, item):
    return {**refused(code), "item": item}


def test_bulk_gives_the_command_for_each_item(send):
    create_items(send, 3)
    assert bulk(send, [3, 1], "set_priority", priority=1) == ok()
    assert [send("show", item=n)["priority"] for n in (1, 2, 3)] == [1, 3, 1]


def test_bulk_goes_in_the_order_of_items(send):
    create_items(send, 2)
    send("set_parent", item=2, parent=1)
    assert bulk(send, [1, 2], "close") == refused_for("open_parts", 1)
    assert bulk(send, [2, 1], "close") == ok()


def test_refused_bulk_changes_nothing(send):
    create_items(send, 2)
    assert bulk(send, [1, 2, 9], "close") == refused_for("unknown_item", 9)
    assert bulk(send, [1, 1], "close") == refused_for("wrong_state", 1)
    assert send("show", item=1)["state"] == "open"
    assert send("journal", item=1) == ok(entries=[])


def test_bulk_counts_the_earlier_steps_for_the_limit(send):
    create_items(send, 2)
    send("add_user", user="ann")
    send("set_limit", user="ann", limit=1)
    bulk(send, [1, 2], "assign", user="ann")
    assert bulk(send, [1, 2], "start") == refused_for("too_much_work", 2)
    assert send("show", item=1)["state"] == "open"


@pytest.mark.parametrize(
    "do",
    ["show", "list", "journal", "search", "load", "create", "add_user",
     "set_role", "set_limit", "protect", "bulk", "nothing"],
)
@pytest.mark.parametrize("items", [[], [9]])
def test_bulk_of_a_command_it_does_not_take(send, do, items):
    assert bulk(send, items, do) == refused("bad_value")


def test_every_command_is_sorted_for_bulk():
    takes_item = {
        "start", "close", "reopen", "set_priority", "edit", "add_label",
        "remove_label", "assign", "block", "unblock", "set_parent", "merge",
        "archive", "unarchive", "set_estimate", "plan", "watch", "unwatch",
    }
    tracker = Tracker()
    for do in tracker._commands:
        change = {"do": do}
        answer = tracker.answer({"do": "bulk", "items": [], "change": change})
        assert answer == (ok() if do in takes_item else refused("bad_value")), do


def test_bulk_replaces_item_and_by_in_change(send):
    create_items(send, 2)
    send("add_user", user="ann")
    change = {"do": "close", "item": 2, "by": "bob"}
    assert send("bulk", items=[1], change=change) == ok()
    assert send("show", item=2)["state"] == "open"
    assert send("journal", item=1)["entries"][0]["by"] is None


def test_bulk_is_one_command_in_the_journal(send):
    create_items(send, 3)
    send("add_user", user="ann")
    send("add_label", item=1, label="x")
    send("add_label", item=2, label="y")
    assert bulk(send, [1, 2], "merge", by=" ann ", into=3) == ok()
    assert send("journal", item=3)["entries"] == [
        {"field": "labels", "from": [], "to": ["x", "y"], "by": "ann"}
    ]


@pytest.mark.parametrize(
    "items, priority, answer",
    [
        ([1, 9], 1, refused_for("unknown_user", 1)),
        ([9, 1], 1, refused_for("unknown_item", 9)),
        ([1], 9, refused_for("bad_value", 1)),
        ([], 1, refused("unknown_user")),
    ],
)
def test_bulk_by_unknown_user(send, items, priority, answer):
    create_items(send, 1)
    assert bulk(send, items, "set_priority", by="bob", priority=priority) == answer
    assert send("show", item=1)["priority"] == 3


def test_bulk_is_protected(send):
    create_items(send, 1)
    send("add_user", user="ann")
    send("add_user", user="gus")
    send("set_role", user="gus", role="guest")
    send("protect", on=True, by="ann")
    assert bulk(send, [1], "close", by="gus") == refused("not_allowed")
    assert bulk(send, [1], "close") == refused("not_allowed")
    assert bulk(send, [1], "close", by="ann") == ok()


def sprint_with_items(send, capacity=10, *estimates):
    """Add the sprint `may` and plan into it one new item for each estimate."""
    send("add_sprint", sprint="may", capacity=capacity)
    for number, hours in enumerate(estimates, start=1):
        send("create", title="a")
        send("set_estimate", item=number, hours=hours)
        assert send("plan", item=number, sprint="may") == ok()


def sprint_answer(send, **fields):
    return send("sprint", sprint="may", **fields)


@pytest.mark.parametrize(
    "name, capacity, code",
    [
        (" ", 1, "bad_value"),
        ("x" * 13, 1, "bad_value"),
        ("june", -1, "bad_value"),
        ("june", 1.5, "bad_value"),
        ("june", True, "bad_value"),
        ("june", None, "bad_value"),
        ("may", -1, "bad_value"),
        (" may ", 1, "exists"),
    ],
)
def test_refused_add_sprint(send, name, capacity, code):
    assert send("add_sprint", sprint="may", capacity=0) == ok()
    assert send("add_sprint", sprint=name, capacity=capacity) == refused(code)
    assert send("sprint", sprint="june") == refused("unknown_sprint")


def test_sprint_answers_items_hours_and_progress(send):
    sprint_with_items(send, 10, 2, 3, 4)
    send("set_priority", item=3, priority=5)
    send("close", item=2)
    answer = sprint_answer(send)
    assert [entry["item"] for entry in answer["items"]] == [3, 1, 2]
    assert (answer["hours"], answer["progress"]) == (6, 33)
    assert sprint_answer(send, first=1) == {**answer, "items": answer["items"][:1]}
    assert sprint_answer(send, first=0) == refused("bad_value")
    send("archive", item=2)
    answer = sprint_answer(send)
    assert [entry["item"] for entry in answer["items"]] == [3, 1]
    assert (answer["hours"], answer["progress"]) == (6, 0)


def test_empty_sprint(send):
    send("add_sprint", sprint="may", capacity=1)
    assert sprint_answer(send) == ok(items=[], hours=0, progress=100)
    assert send("sprint", sprint=None) == refused("unknown_sprint")


def test_plan_sets_and_journals_the_sprint(send):
    sprint_with_items(send, 10, 1)
    assert send("show", item=1)["sprint"] == "may"
    assert send("plan", item=1, sprint=None) == ok()
    assert send("show", item=1)["sprint"] is None
    assert send("journal", item=1, first=1) == ok(
        entries=[{"field": "sprint", "from": "may", "to": None, "by": None}]
    )


@pytest.mark.parametrize(
    "fields, code",
    [
        ({"item": 9, "sprint": "no"}, "unknown_item"),
        ({"item": 1, "sprint": "no", "by": "zed"}, "unknown_user"),
        ({"item": 1, "sprint": "no"}, "unknown_sprint"),
        ({"item": 1, "sprint": "may"}, "archived"),
        ({"item": 1, "sprint": "may", "by": "zed"}, "unknown_user"),
    ],
)
def test_error_order_of_plan(send, fields, code):
    sprint_with_items(send)
    send("create", title="a")
    send("close", item=1)
    send("archive", item=1)
    assert send("plan", **fields) == refused(code)


def test_plan_and_set_estimate_keep_within_the_capacity(send):
    sprint_with_items(send, 5, 5, 0)
    send("create", title="a")
    send("set_estimate", item=3, hours=1)
    assert send("plan", item=3, sprint="may") == refused("sprint_full")
    assert send("set_estimate", item=2, hours=1) == refused("sprint_full")
    assert send("show", item=2)["estimate"] == 0
    assert send("show", item=3)["sprint"] is None
    assert send("set_estimate", item=1, hours=4) == ok(before=5)
    assert send("plan", item=3, sprint="may") == ok()


@pytest.mark.parametrize("do", ["create", "reopen", "set_parent"])
def test_reopening_keeps_within_the_capacity(send, do):
    sprint_with_items(send, 5, 5)
    send("close", item=1)
    send("create", title="part")
    if do == "reopen":
        send("set_parent", item=2, parent=1)
        send("close", item=2)
        send("close", item=1)
    send("create", title="filler")
    send("set_estimate", item=3, hours=1)
    send("plan", item=3, sprint="may")
    fields = {
        "create": {"title": "new", "parent": 1},
        "reopen": {"item": 2},
        "set_parent": {"item": 2, "parent": 1},
    }[do]
    before = [send("show", item=n) for n in (1, 2, 3)]
    assert send(do, **fields) == refused("sprint_full")
    assert [send("show", item=n) for n in (1, 2, 3)] == before
    assert send("show", item=4) == refused("unknown_item")


def test_done_item_can_be_planned_into_a_full_sprint(send):
    sprint_with_items(send, 0)
    send("create", title="a")
    send("set_estimate", item=1, hours=3)
    send("close", item=1)
    assert send("plan", item=1, sprint="may") == ok()
    assert send("reopen", item=1) == refused("sprint_full")


def test_refused_bulk_of_plan_changes_nothing(send):
    send("add_sprint", sprint="may", capacity=3)
    create_items(send, 2)
    bulk(send, [1, 2], "set_estimate", hours=2)
    assert bulk(send, [1, 2], "plan", sprint="may") == refused_for("sprint_full", 2)
    assert sprint_answer(send)["items"] == []
    assert send("journal", item=1, first=1)["entries"][0]["field"] == "estimate"


def test_sprints_are_protected(send):
    sprint_with_items(send)
    send("create", title="a")
    send("protect", on=True)
    assert send("add_sprint", sprint="june", capacity=1) == refused("not_allowed")
    assert send("plan", item=1, sprint="may") == refused("not_allowed")
    assert sprint_answer(send)["ok"]


def two_sprints(send, *estimates, june=10):
    """Add `may` with one item for each estimate, and `june` with that capacity."""
    sprint_with_items(send, 10, *estimates)
    assert send("add_sprint", sprint="june", capacity=june) == ok()


def close_may(send, into="june", **fields):
    return send("close_sprint", sprint="may", into=into, **fields)


@pytest.mark.parametrize("into", [" june ", None])
def test_close_sprint_moves_what_is_not_done(send, into):
    two_sprints(send, 1, 2, 3, 4)
    send("start", item=2)
    send("close", item=3)
    send("close", item=4)
    send("archive", item=4)
    assert close_may(send, into) == ok()
    target = into and into.strip()
    assert shown(send, "sprint", 1, 2, 3, 4) == [target, target, "may", "may"]
    assert shown(send, "state", 1, 2) == ["open", "doing"]
    assert send("journal", item=1)["entries"][0] == {
        "field": "sprint", "from": "may", "to": target, "by": None
    }


def test_closed_sprint_answers_sprint_and_keeps_its_name(send):
    two_sprints(send, 2)
    send("close", item=1)
    close_may(send)
    answer = sprint_answer(send)
    assert [item["item"] for item in answer["items"]] == [1]
    assert (answer["hours"], answer["progress"]) == (0, 100)
    assert send("add_sprint", sprint=" may ", capacity=1) == refused("exists")


@pytest.mark.parametrize(
    "do, fields",
    [
        ("plan", {"item": 1, "sprint": "may"}),
        ("close_sprint", {"sprint": "may", "into": None}),
        ("close_sprint", {"sprint": "june", "into": "may"}),
    ],
)
def test_closed_sprint_is_unknown(send, do, fields):
    two_sprints(send, 2)
    send("close", item=1)
    close_may(send)
    assert send(do, **fields) == refused("unknown_sprint")
    assert send("plan", item=1, sprint="june") == ok()


@pytest.mark.parametrize(
    "sprint, into, extra, code",
    [
        ("may", " may", {}, "bad_value"),
        ("no", "no", {"by": "zed"}, "bad_value"),
        ("no", "june", {"by": "zed"}, "unknown_user"),
        ("no", "june", {}, "unknown_sprint"),
        ("may", "no", {}, "unknown_sprint"),
        (None, None, {}, "unknown_sprint"),
    ],
)
def test_refused_close_sprint(send, sprint, into, extra, code):
    two_sprints(send, 1)
    assert send("close_sprint", sprint=sprint, into=into, **extra) == refused(code)
    assert send("plan", item=1, sprint="may") == ok()


def test_close_sprint_into_a_full_sprint_changes_nothing(send):
    two_sprints(send, 1, 2, june=2)
    assert close_may(send) == refused("sprint_full")
    assert shown(send, "sprint", 1, 2) == ["may", "may"]
    assert send("plan", item=1, sprint="may") == ok()


def test_closed_sprint_keeps_its_capacity(send):
    two_sprints(send, 10, 0)
    send("close", item=1)
    close_may(send)
    assert send("set_estimate", item=1, hours=11) == ok(before=10)
    assert send("reopen", item=1) == refused("sprint_full")


def test_close_sprint_is_protected_and_not_bulked(send):
    two_sprints(send)
    assert bulk(send, [], "close_sprint") == refused("bad_value")
    send("add_user", user="ann")
    send("protect", on=True, by="ann")
    assert close_may(send) == refused("not_allowed")
    assert close_may(send, by="ann") == ok()


def test_closed_sprint_is_unknown_to_bulk_and_to_planning_again(send):
    two_sprints(send, 2)
    send("close", item=1)
    close_may(send)
    assert send("plan", item=1, sprint="may") == refused("unknown_sprint")
    assert bulk(send, [1], "plan", sprint="may") == refused_for("unknown_sprint", 1)
