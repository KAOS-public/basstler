import pytest

from tracker import Tracker


def refused(code):
    return {"ok": False, "error": code}


def test_create_numbers_items_and_trims_titles(send):
    assert send("create", title="  Paint the door \t") == {"ok": True, "item": 1}
    assert send("create", title="Fix the roof") == {"ok": True, "item": 2}
    assert send("show", item=1) == {
        "ok": True, "item": 1, "title": "Paint the door", "state": "open",
        "priority": 3, "labels": [], "assignee": None,
        "blocked_by": [], "parent": None, "archived": False,
        "estimate": 0, "sprint": None,
    }


@pytest.mark.parametrize("title", ["", "   ", "\t\n"])
def test_empty_title_is_refused_and_uses_no_number(send, title):
    assert send("create", title=title) == refused("bad_value")
    assert send("list") == {"ok": True, "items": []}
    assert send("create", title="A") == {"ok": True, "item": 1}


def test_close_and_reopen(send):
    send("create", title="A")
    assert send("reopen", item=1) == refused("wrong_state")
    assert send("close", item=1) == {"ok": True}
    assert send("show", item=1)["state"] == "done"
    assert send("close", item=1) == refused("wrong_state")
    assert send("show", item=1)["state"] == "done"
    assert send("reopen", item=1) == {"ok": True}
    assert send("show", item=1)["state"] == "open"


def test_list_shows_all_items(send):
    send("create", title="A")
    send("create", title="Bé")
    send("close", item=2)
    assert send("list") == {"ok": True, "items": [
        {"item": 1, "title": "A", "state": "open", "priority": 3},
        {"item": 2, "title": "Bé", "state": "done", "priority": 3},
    ]}


@pytest.mark.parametrize("do", ["show", "start", "close", "reopen"])
@pytest.mark.parametrize("number", [0, -1, 2])
def test_unknown_item(send, do, number):
    send("create", title="A")
    assert send(do, item=number) == refused("unknown_item")


def test_unknown_command(send):
    assert send("delete", item=7) == refused("unknown_command")


def test_start_moves_an_open_item_to_doing(send):
    send("create", title="A")
    assert send("start", item=1) == {"ok": True}
    assert send("show", item=1)["state"] == "doing"


@pytest.mark.parametrize("before", [["start"], ["close"]])
def test_start_is_refused_unless_open(send, before):
    send("create", title="A")
    for do in before:
        send(do, item=1)
    state = send("show", item=1)["state"]
    assert send("start", item=1) == refused("wrong_state")
    assert send("show", item=1)["state"] == state


def test_close_works_from_doing(send):
    send("create", title="A")
    send("start", item=1)
    assert send("reopen", item=1) == refused("wrong_state")
    assert send("close", item=1) == {"ok": True}
    assert send("show", item=1)["state"] == "done"


def create_one_item_per_state_and_a_second_open_one(send):
    for title in "ABCD":
        send("create", title=title)
    send("start", item=2)
    send("close", item=3)


def listed(send, **fields):
    return [item["item"] for item in send("list", **fields)["items"]]


@pytest.mark.parametrize(
    "state, numbers", [("open", [1, 4]), ("doing", [2]), ("done", [3])]
)
def test_list_by_state(send, state, numbers):
    create_one_item_per_state_and_a_second_open_one(send)
    assert listed(send, state=state) == numbers


@pytest.mark.parametrize("state", ["closed", "", "Open", None, 1, ["open"]])
def test_list_refuses_other_states(send, state):
    assert send("list", state=state) == refused("bad_value")


@pytest.mark.parametrize(
    "fields, numbers",
    [
        ({"first": 1}, [1]),
        ({"first": 3}, [1, 2, 3]),
        ({"first": 99}, [1, 2, 3, 4]),
        ({"first": 1, "state": "open"}, [1]),
        ({"first": 1, "state": "done"}, [3]),
    ],
)
def test_list_holds_only_the_first_entries(send, fields, numbers):
    create_one_item_per_state_and_a_second_open_one(send)
    assert listed(send, **fields) == numbers


@pytest.mark.parametrize("first", [0, -1, 1.5, 2.0, "1", True, None, [1]])
def test_list_refuses_bad_first(send, first):
    send("create", title="A")
    assert send("list", first=first) == refused("bad_value")


@pytest.mark.parametrize("priority", [1, 5])
def test_set_priority_answers_with_the_priority_before(send, priority):
    send("create", title="A")
    assert send("set_priority", item=1, priority=priority) == {
        "ok": True, "before": 3
    }
    assert send("show", item=1)["priority"] == priority
    assert send("set_priority", item=1, priority=2) == {
        "ok": True, "before": priority
    }


@pytest.mark.parametrize("priority", [0, 6, -1, 2.0, 2.5, "2", True, None, [2]])
def test_set_priority_refuses_other_values(send, priority):
    send("create", title="A")
    assert send("set_priority", item=1, priority=priority) == refused("bad_value")
    assert send("show", item=1)["priority"] == 3


def test_set_priority_checks_the_value_before_the_item(send):
    assert send("set_priority", item=1, priority=9) == refused("bad_value")
    assert send("set_priority", item=1, priority=2) == refused("unknown_item")


def test_set_priority_works_on_done_items(send):
    send("create", title="A")
    send("close", item=1)
    assert send("set_priority", item=1, priority=1) == {"ok": True, "before": 3}


@pytest.mark.parametrize(
    "fields, numbers",
    [
        ({}, [3, 1, 4, 2]),
        ({"first": 2}, [3, 1]),
        ({"state": "open"}, [1, 4, 2]),
        ({"state": "open", "first": 1}, [1]),
    ],
)
def test_list_is_sorted_from_priority_5_down_then_by_number(send, fields, numbers):
    for title in "ABCD":
        send("create", title=title)
    send("close", item=3)
    send("set_priority", item=2, priority=1)
    send("set_priority", item=3, priority=5)
    assert listed(send, **fields) == numbers


def change(field, old, new, by=None):
    return {"field": field, "from": old, "to": new, "by": by}


def journal(send, item=1, **fields):
    return send("journal", item=item, **fields)


def test_creating_writes_nothing(send):
    send("create", title="A")
    assert journal(send) == {"ok": True, "entries": []}


def test_journal_begins_with_what_the_last_command_did(send):
    send("create", title="A")
    send("start", item=1)
    send("set_priority", item=1, priority=1)
    send("close", item=1)
    send("reopen", item=1)
    assert journal(send) == {"ok": True, "entries": [
        change("state", "done", "open"),
        change("state", "doing", "done"),
        change("priority", 3, 1),
        change("state", "open", "doing"),
    ]}


def test_each_item_has_its_own_journal(send):
    send("create", title="A")
    send("create", title="B")
    send("start", item=2)
    assert journal(send, item=1)["entries"] == []
    assert journal(send, item=2)["entries"] == [change("state", "open", "doing")]


def test_commands_that_change_no_value_write_nothing(send):
    send("create", title="A")
    send("set_priority", item=1, priority=3)
    send("reopen", item=1)
    send("set_priority", item=1, priority=9)
    send("show", item=1)
    send("list")
    journal(send)
    assert journal(send)["entries"] == []


def test_journal_holds_only_the_first_entries(send):
    send("create", title="A")
    send("start", item=1)
    send("close", item=1)
    assert journal(send, first=1)["entries"] == [change("state", "doing", "done")]
    assert len(journal(send, first=9)["entries"]) == 2


def test_journal_checks_first_before_the_item(send):
    assert journal(send, first=0) == refused("bad_value")
    assert journal(send) == refused("unknown_item")


@pytest.mark.parametrize("state_change", [[], ["start"], ["close"]])
def test_edit_changes_the_title_in_every_state(send, state_change):
    send("create", title="A")
    for do in state_change:
        send(do, item=1)
    assert send("edit", item=1, title="  Paint both doors\t") == {"ok": True}
    assert send("show", item=1)["title"] == "Paint both doors"
    assert journal(send)["entries"][0] == change(
        "title", "A", "Paint both doors"
    )


@pytest.mark.parametrize("title", ["", " \t\n", None, 7])
def test_edit_refuses_bad_titles_before_looking_for_the_item(send, title):
    send("create", title="A")
    assert send("edit", item=1, title=title) == refused("bad_value")
    assert send("edit", item=2, title=title) == refused("bad_value")
    assert send("show", item=1)["title"] == "A"


def labels(send):
    return send("show", item=1)["labels"]


def test_labels_are_trimmed_lower_case_and_in_alphabetical_order(send):
    send("create", title="A")
    for label in [" Outside\t", "wood", "Door"]:
        assert send("add_label", item=1, label=label) == {"ok": True}
    assert labels(send) == ["door", "outside", "wood"]
    assert send("remove_label", item=1, label=" OUTSIDE ") == {"ok": True}
    assert labels(send) == ["door", "wood"]


def test_label_changes_are_written_in_the_journal(send):
    send("create", title="A")
    send("add_label", item=1, label="b")
    send("add_label", item=1, label="a")
    send("remove_label", item=1, label="b")
    assert journal(send)["entries"] == [
        change("labels", ["a", "b"], ["a"]),
        change("labels", ["b"], ["a", "b"]),
        change("labels", [], ["b"]),
    ]


def test_adding_a_present_or_removing_an_absent_label_changes_nothing(send):
    send("create", title="A")
    send("add_label", item=1, label="outside")
    assert send("add_label", item=1, label="Outside") == {"ok": True}
    assert send("remove_label", item=1, label="inside") == {"ok": True}
    assert labels(send) == ["outside"]
    assert len(journal(send)["entries"]) == 1


@pytest.mark.parametrize("do", ["add_label", "remove_label"])
@pytest.mark.parametrize("label", ["", " \t\n", None, 7, ["a"]])
def test_bad_labels_are_refused_before_looking_for_the_item(send, do, label):
    send("create", title="A")
    assert send(do, item=1, label=label) == refused("bad_value")
    assert send(do, item=2, label=label) == refused("bad_value")
    assert labels(send) == []


@pytest.mark.parametrize(
    "do, fields",
    [
        ("edit", {"title": "B"}),
        ("add_label", {"label": "a"}),
        ("remove_label", {"label": "a"}),
    ],
)
def test_changes_to_an_unknown_item_are_refused(send, do, fields):
    assert send(do, item=1, **fields) == refused("unknown_item")


def test_add_user_refuses_a_name_in_use(send):
    assert send("add_user", user="ann") == {"ok": True}
    assert send("add_user", user="ann") == refused("exists")
    assert send("add_user", user=" ann\t") == refused("exists")
    assert send("add_user", user="bob") == {"ok": True}


@pytest.mark.parametrize("user", ["", " \t\n", None, 7, ["ann"]])
def test_add_user_refuses_bad_names(send, user):
    assert send("add_user", user=user) == refused("bad_value")


def test_assign_sets_and_clears_the_assignee_and_writes_the_journal(send):
    send("create", title="A")
    send("add_user", user="ann")
    assert send("assign", item=1, user=" ann ") == {"ok": True}
    assert send("show", item=1)["assignee"] == "ann"
    assert send("assign", item=1, user="ann") == {"ok": True}
    assert send("assign", item=1, user=None) == {"ok": True}
    assert send("show", item=1)["assignee"] is None
    assert journal(send)["entries"] == [
        change("assignee", "ann", None),
        change("assignee", None, "ann"),
    ]


def test_assign_refuses_an_unknown_user_and_changes_nothing(send):
    send("create", title="A")
    send("add_user", user="ann")
    send("assign", item=1, user="ann")
    assert send("assign", item=1, user="bob") == refused("unknown_user")
    assert send("show", item=1)["assignee"] == "ann"
    assert len(journal(send)["entries"]) == 1


@pytest.mark.parametrize("fields", [{}, {"user": ""}, {"user": 7}])
def test_assign_checks_the_value_before_the_item(send, fields):
    assert send("assign", item=1, **fields) == refused("bad_value")


@pytest.mark.parametrize("user", ["bob", None])
def test_assign_checks_the_item_before_the_user(send, user):
    assert send("assign", item=1, user=user) == refused("unknown_item")


def create_items(send, count):
    for number in range(count):
        send("create", title=f"Item {number + 1}")


def blocked_by(send, item=1):
    return send("show", item=item)["blocked_by"]


def test_block_and_unblock_keep_the_numbers_in_order(send):
    create_items(send, 3)
    assert send("block", item=1, blocker=3) == {"ok": True}
    assert send("block", item=1, blocker=2) == {"ok": True}
    assert blocked_by(send) == [2, 3]
    assert send("unblock", item=1, blocker=2) == {"ok": True}
    assert blocked_by(send) == [3]
    assert journal(send)["entries"] == [
        change("blocked_by", [2, 3], [3]),
        change("blocked_by", [3], [2, 3]),
        change("blocked_by", [], [3]),
    ]


def test_blocking_twice_or_unblocking_what_does_not_block_changes_nothing(send):
    create_items(send, 3)
    send("block", item=1, blocker=2)
    assert send("block", item=1, blocker=2) == {"ok": True}
    assert send("unblock", item=1, blocker=3) == {"ok": True}
    assert blocked_by(send) == [2]
    assert len(journal(send)["entries"]) == 1


@pytest.mark.parametrize("do", ["block", "unblock"])
@pytest.mark.parametrize("item, blocker", [(9, 1), (1, 9)])
def test_blocking_needs_two_known_items(send, do, item, blocker):
    create_items(send, 1)
    assert send(do, item=item, blocker=blocker) == refused("unknown_item")


def test_a_done_item_gets_no_new_blocker(send):
    create_items(send, 3)
    send("block", item=1, blocker=2)
    send("close", item=2)
    send("close", item=1)
    assert send("block", item=1, blocker=3) == refused("wrong_state")
    assert send("block", item=1, blocker=1) == refused("wrong_state")
    assert send("block", item=1, blocker=2) == {"ok": True}
    assert blocked_by(send) == [2]
    assert send("unblock", item=1, blocker=2) == {"ok": True}


@pytest.mark.parametrize("item, blocker", [(1, 1), (2, 1), (3, 1)])
def test_no_item_may_wait_for_itself(send, item, blocker):
    create_items(send, 3)
    send("block", item=1, blocker=2)
    send("block", item=2, blocker=3)
    before = blocked_by(send, item)
    assert send("block", item=item, blocker=blocker) == refused("cycle")
    assert blocked_by(send, item) == before


@pytest.mark.parametrize("first", [[], ["start"]])
def test_a_blocked_item_is_not_closed(send, first):
    create_items(send, 2)
    for earlier in first:
        send(earlier, item=1)
    send("block", item=1, blocker=2)
    item = send("show", item=1)
    entries = journal(send)["entries"]
    assert send("close", item=1) == refused("blocked")
    assert send("show", item=1) == item
    assert journal(send)["entries"] == entries
    send("close", item=2)
    assert send("close", item=1) == {"ok": True}


def test_a_blocked_item_is_started_but_stays_blocked(send):
    create_items(send, 2)
    send("block", item=1, blocker=2)
    assert send("start", item=1) == {"ok": True}
    assert send("show", item=1)["state"] == "doing"
    assert blocked_by(send) == [2]
    assert send("close", item=1) == refused("blocked")


def test_every_blocker_must_be_done_or_taken_back(send):
    create_items(send, 3)
    send("block", item=1, blocker=2)
    send("block", item=1, blocker=3)
    send("close", item=2)
    assert send("close", item=1) == refused("blocked")
    send("unblock", item=1, blocker=3)
    assert send("close", item=1) == {"ok": True}


def test_reopening_is_allowed_while_blocked(send):
    create_items(send, 2)
    send("block", item=1, blocker=2)
    send("close", item=2)
    send("close", item=1)
    send("reopen", item=2)
    assert send("reopen", item=1) == {"ok": True}
    assert send("close", item=1) == refused("blocked")


def test_wrong_state_is_checked_before_blocked(send):
    create_items(send, 2)
    send("block", item=1, blocker=2)
    send("close", item=2)
    send("close", item=1)
    send("reopen", item=2)
    assert send("close", item=1) == refused("wrong_state")


@pytest.mark.parametrize(
    "state, answer, after",
    [
        ("doing", {"ok": True}, "doing"),
        ("done", {"ok": False, "error": "blocked"}, "open"),
    ],
)
def test_blocked_also_holds_for_commands_added_later(state, answer, after):
    tracker = Tracker()

    def force(command):
        tracker._find(command)["state"] = state
        return {}

    tracker._commands["force"] = force
    for title in "AB":
        tracker.execute({"do": "create", "title": title})
    tracker.execute({"do": "block", "item": 1, "blocker": 2})
    assert tracker.execute({"do": "force", "item": 1}) == answer
    assert tracker.execute({"do": "show", "item": 1})["state"] == after


def create_chain(send, count=3):
    """Items where each one after the first is a part of the one before."""
    send("create", title="Item 1")
    for number in range(2, count + 1):
        send("create", title=f"Item {number}", parent=number - 1)


def states(send, count=3):
    return [send("show", item=n)["state"] for n in range(1, count + 1)]


def close_from_the_bottom(send, count=3):
    for number in range(count, 0, -1):
        assert send("close", item=number) == {"ok": True}


def test_set_parent_answers_with_the_parent_before_and_writes_the_journal(send):
    create_items(send, 3)
    assert send("set_parent", item=3, parent=1) == {"ok": True, "before": None}
    assert send("set_parent", item=3, parent=2) == {"ok": True, "before": 1}
    assert send("set_parent", item=3, parent=None) == {"ok": True, "before": 2}
    assert send("show", item=3)["parent"] is None
    assert journal(send, item=3)["entries"] == [
        change("parent", 2, None),
        change("parent", 1, 2),
        change("parent", None, 1),
    ]


def test_create_can_carry_a_parent_or_null(send):
    create_items(send, 1)
    send("create", title="B", parent=1)
    send("create", title="C", parent=None)
    assert send("show", item=2)["parent"] == 1
    assert send("show", item=3)["parent"] is None


@pytest.mark.parametrize("parent", ["1", 1.0, True, [1], {}])
def test_bad_parents_are_refused_before_looking_for_items(send, parent):
    assert send("set_parent", item=9, parent=parent) == refused("bad_value")
    assert send("create", title="A", parent=parent) == refused("bad_value")
    assert send("list")["items"] == []


def test_set_parent_needs_a_parent_field_and_known_items(send):
    create_items(send, 1)
    assert send("set_parent", item=1) == refused("bad_value")
    assert send("set_parent", item=9, parent=None) == refused("unknown_item")
    assert send("set_parent", item=1, parent=9) == refused("unknown_item")
    assert send("create", title="B", parent=2) == refused("unknown_item")
    assert send("create", title="B") == {"ok": True, "item": 2}


@pytest.mark.parametrize("item, parent", [(1, 1), (1, 2), (1, 3), (2, 3)])
def test_no_item_may_be_a_part_of_itself(send, item, parent):
    create_chain(send)
    before = send("show", item=item)
    assert send("set_parent", item=item, parent=parent) == refused("cycle")
    assert send("show", item=item) == before


@pytest.mark.parametrize("part_state", [[], ["start"]])
def test_an_item_with_an_open_part_is_not_closed(send, part_state):
    create_chain(send, 2)
    for do in part_state:
        send(do, item=2)
    send("start", item=1)
    assert send("close", item=1) == refused("open_parts")
    assert states(send, 1) == ["doing"]
    assert journal(send)["entries"] == [change("state", "open", "doing")]
    send("close", item=2)
    assert send("close", item=1) == {"ok": True}


def test_refused_close_leaves_the_items_above_alone(send):
    create_chain(send)
    send("start", item=1)
    assert send("close", item=2) == refused("open_parts")
    assert states(send) == ["doing", "open", "open"]


def test_blocked_is_checked_before_open_parts(send):
    create_chain(send, 2)
    send("create", title="Blocker")
    send("block", item=1, blocker=3)
    assert send("close", item=1) == refused("blocked")


@pytest.mark.parametrize(
    "do, fields",
    [
        ("reopen", {"item": 3}),
        ("create", {"title": "D", "parent": 3}),
    ],
)
def test_an_unfinished_part_opens_everything_above(send, do, fields):
    create_chain(send)
    close_from_the_bottom(send)
    assert send(do, **fields)["ok"]
    assert states(send) == ["open", "open", "open"]
    assert journal(send)["entries"][0] == change("state", "done", "open")


def test_moving_an_open_part_under_a_done_item_opens_it(send):
    create_chain(send, 2)
    close_from_the_bottom(send, 2)
    send("create", title="C")
    assert send("set_parent", item=3, parent=2) == {"ok": True, "before": None}
    assert states(send) == ["open", "open", "open"]


def test_a_started_item_above_a_reopened_one_becomes_open(send):
    create_chain(send)
    send("close", item=3)
    send("close", item=2)
    send("start", item=1)
    send("reopen", item=3)
    assert states(send) == ["open", "open", "open"]


def test_a_new_part_of_a_started_item_leaves_it_started(send):
    create_items(send, 1)
    send("start", item=1)
    send("create", title="B", parent=1)
    assert states(send, 1) == ["doing"]


def tracker_with_command(handler, *commands):
    tracker = Tracker()
    tracker._commands["later"] = lambda command: handler(tracker) or {}
    for command in commands:
        tracker.execute(command)
    return tracker


def state_of(tracker, number):
    return tracker.execute({"do": "show", "item": number})["state"]


def test_parts_also_hold_for_commands_added_later():
    def open_the_part(tracker):
        tracker._items[2]["state"] = "doing"

    def close_the_whole(tracker):
        tracker._items[1]["state"] = "done"

    create = {"do": "create", "title": "A"}
    tracker = tracker_with_command(
        open_the_part, create, {**create, "parent": 1},
        {"do": "close", "item": 2}, {"do": "close", "item": 1},
    )
    assert tracker.execute({"do": "later"}) == {"ok": True}
    assert state_of(tracker, 1) == "open"
    tracker._commands["later"] = lambda command: close_the_whole(tracker) or {}
    assert tracker.execute({"do": "later"}) == refused("open_parts")
    assert state_of(tracker, 1) == "open"


def test_a_later_command_cannot_close_what_its_reopening_blocks():
    def add_part_and_close(tracker):
        tracker._items[3]["parent"] = 1
        tracker._items[2]["state"] = "done"

    create = {"do": "create", "title": "A"}
    tracker = tracker_with_command(
        add_part_and_close, create, create, create,
        {"do": "block", "item": 2, "blocker": 1}, {"do": "close", "item": 1},
    )
    assert tracker.execute({"do": "later"}) == refused("blocked")
    assert state_of(tracker, 1) == "done"


def create_items_to_search(send):
    send("add_user", user="ann")
    send("add_user", user="bob")
    for title in ["Paint the DOOR", "Door frame", "Fix the roof", "Outdoor lamp"]:
        send("create", title=title)
    for number in (1, 3):
        send("add_label", item=number, label="outside")
    send("assign", item=1, user="ann")
    send("assign", item=2, user="bob")
    send("close", item=2)
    send("set_priority", item=4, priority=5)


def found(send, **fields):
    return [item["item"] for item in send("search", **fields)["items"]]


@pytest.mark.parametrize(
    "fields, numbers",
    [
        ({}, [4, 1, 2, 3]),
        ({"text": "door"}, [4, 1, 2]),
        ({"text": " dOoR "}, [4, 1, 2]),
        ({"text": "the d"}, [1]),
        ({"text": "window"}, []),
        ({"label": " OutSide "}, [1, 3]),
        ({"label": "out"}, []),
        ({"state": "done"}, [2]),
        ({"state": "doing"}, []),
        ({"assignee": " ann "}, [1]),
        ({"assignee": None}, [4, 3]),
        ({"text": "door", "label": "outside", "state": "open",
          "assignee": "ann"}, [1]),
        ({"text": "door", "state": "open"}, [4, 1]),
        ({"label": "outside", "assignee": None}, [3]),
        ({"text": "door", "first": 2}, [4, 1]),
    ],
)
def test_search_finds_the_items_that_meet_all_conditions(send, fields, numbers):
    create_items_to_search(send)
    assert found(send, **fields) == numbers


def test_search_answers_like_list_and_writes_nothing(send):
    send("create", title="Große Tür")
    assert send("search", text="GROSSE TÜR") == {"ok": True, "items": [
        {"item": 1, "title": "Große Tür", "state": "open", "priority": 3},
    ]}
    assert journal(send)["entries"] == []


@pytest.mark.parametrize(
    "fields",
    [
        {"text": ""}, {"text": "  "}, {"text": None}, {"text": 7},
        {"label": ""}, {"label": None},
        {"state": "closed"}, {"state": None},
        {"assignee": ""}, {"assignee": 7},
        {"first": 0},
        {"assignee": "eve", "state": "closed"},
        {"assignee": "eve", "first": 0},
    ],
)
def test_search_refuses_bad_values(send, fields):
    assert send("search", **fields) == refused("bad_value")


def test_search_refuses_an_unknown_user_even_without_items(send):
    assert send("search", assignee="eve") == refused("unknown_user")


def archive(send, *numbers):
    for number in numbers:
        send("close", item=number)
        assert send("archive", item=number) == {"ok": True}


def everything_about(send, *numbers):
    return [(send("show", item=n), journal(send, item=n)) for n in numbers]


def test_archive_and_unarchive_set_the_field_and_write_the_journal(send):
    create_items(send, 1)
    archive(send, 1)
    assert send("show", item=1)["archived"] is True
    assert send("unarchive", item=1) == {"ok": True}
    assert send("show", item=1)["archived"] is False
    assert journal(send)["entries"][:2] == [
        change("archived", True, False),
        change("archived", False, True),
    ]


@pytest.mark.parametrize("before", [[], ["start"]])
def test_only_done_items_are_archived(send, before):
    create_items(send, 1)
    for do in before:
        send(do, item=1)
    assert send("archive", item=1) == refused("wrong_state")
    assert send("show", item=1)["archived"] is False


def test_unarchive_needs_an_archived_item(send):
    create_items(send, 1)
    assert send("unarchive", item=1) == refused("wrong_state")
    assert send("unarchive", item=9) == refused("unknown_item")
    assert send("archive", item=9) == refused("unknown_item")


def test_archived_items_are_in_no_list_or_search(send):
    create_items(send, 3)
    archive(send, 1)
    assert listed(send) == [2, 3]
    assert listed(send, state="done") == []
    assert listed(send, first=1) == [2]
    assert found(send, text="item") == [2, 3]
    send("unarchive", item=1)
    assert listed(send) == [1, 2, 3]


@pytest.mark.parametrize(
    "do, fields",
    [
        ("archive", {"item": 1}),
        ("start", {"item": 1}),
        ("close", {"item": 1}),
        ("reopen", {"item": 1}),
        ("set_priority", {"item": 1, "priority": 1}),
        ("edit", {"item": 1, "title": "B"}),
        ("add_label", {"item": 1, "label": "a"}),
        ("remove_label", {"item": 1, "label": "a"}),
        ("assign", {"item": 1, "user": None}),
        ("block", {"item": 1, "blocker": 2}),
        ("block", {"item": 1, "blocker": 1}),
        ("block", {"item": 2, "blocker": 1}),
        ("unblock", {"item": 1, "blocker": 2}),
        ("unblock", {"item": 2, "blocker": 1}),
        ("set_parent", {"item": 1, "parent": None}),
        ("set_parent", {"item": 2, "parent": 1}),
        ("set_parent", {"item": 1, "parent": 1}),
        ("create", {"title": "C", "parent": 1}),
    ],
)
def test_commands_that_name_an_archived_item_are_refused(send, do, fields):
    create_items(send, 2)
    archive(send, 1)
    before = everything_about(send, 1, 2)
    assert send(do, **fields) == refused("archived")
    assert everything_about(send, 1, 2) == before
    assert send("create", title="Next") == {"ok": True, "item": 3}


@pytest.mark.parametrize(
    "do, fields, error",
    [
        ("set_priority", {"item": 1, "priority": 9}, "bad_value"),
        ("block", {"item": 1, "blocker": 9}, "unknown_item"),
        ("assign", {"item": 1, "user": "eve"}, "unknown_user"),
    ],
)
def test_earlier_errors_come_before_archived(send, do, fields, error):
    create_items(send, 1)
    archive(send, 1)
    assert send(do, **fields) == refused(error)


@pytest.mark.parametrize(
    "do, fields",
    [
        ("reopen", {"item": 2}),
        ("create", {"title": "D", "parent": 2}),
        ("set_parent", {"item": 3, "parent": 2}),
    ],
)
def test_an_archived_item_is_not_opened_by_its_parts(send, do, fields):
    create_chain(send, 2)
    send("create", title="C")
    send("close", item=2)
    archive(send, 1)
    before = everything_about(send, 1, 2, 3)
    assert send(do, **fields) == refused("archived")
    assert everything_about(send, 1, 2, 3) == before


def test_archived_comes_before_blocked(send):
    create_chain(send, 2)
    send("create", title="C")
    send("block", item=3, blocker=2)
    send("close", item=2)
    archive(send, 1)
    send("start", item=3)
    assert send("set_parent", item=3, parent=2) == refused("archived")


def test_an_archived_item_counts_as_done_for_those_waiting(send):
    create_items(send, 2)
    send("block", item=2, blocker=1)
    archive(send, 1)
    assert send("close", item=2) == {"ok": True}


def test_an_archived_part_counts_as_done_for_its_whole(send):
    create_chain(send, 2)
    archive(send, 2)
    assert send("close", item=1) == {"ok": True}


@pytest.mark.parametrize("field, value", [("priority", 1), ("title", "B")])
def test_commands_added_later_cannot_change_archived_items(field, value):
    def change_all(tracker):
        for item in tracker._items.values():
            item[field] = value

    create = {"do": "create", "title": "A"}
    tracker = tracker_with_command(
        change_all, create, create,
        {"do": "close", "item": 1}, {"do": "archive", "item": 1},
    )
    before = tracker.execute({"do": "show", "item": 2})
    assert tracker.execute({"do": "later"}) == refused("archived")
    assert tracker.execute({"do": "show", "item": 2}) == before


def test_commands_added_later_cannot_name_archived_items():
    def only_look(tracker):
        tracker._find({"item": 1})

    tracker = tracker_with_command(
        only_look, {"do": "create", "title": "A"},
        {"do": "close", "item": 1}, {"do": "archive", "item": 1},
    )
    assert tracker.execute({"do": "later"}) == refused("archived")


def test_set_estimate_answers_with_the_hours_before_and_writes_the_journal(send):
    create_items(send, 1)
    assert send("set_estimate", item=1, hours=5) == {"ok": True, "before": 0}
    assert send("set_estimate", item=1, hours=0) == {"ok": True, "before": 5}
    assert send("show", item=1)["estimate"] == 0
    assert journal(send)["entries"] == [
        change("estimate", 5, 0),
        change("estimate", 0, 5),
    ]


@pytest.mark.parametrize("hours", [-1, 1.5, 2.0, "2", True, None, [2]])
def test_set_estimate_refuses_other_values_before_the_item(send, hours):
    assert send("set_estimate", item=9, hours=hours) == refused("bad_value")


def test_set_estimate_needs_hours_and_a_known_item_that_is_not_archived(send):
    assert send("set_estimate", item=1) == refused("bad_value")
    assert send("set_estimate", item=1, hours=1) == refused("unknown_item")
    create_items(send, 1)
    archive(send, 1)
    assert send("set_estimate", item=1, hours=1) == refused("archived")
    assert send("show", item=1)["estimate"] == 0


def create_estimated_items(send, *assigned_hours):
    for user in ("ann", "bob"):
        send("add_user", user=user)
    for number, (user, hours) in enumerate(assigned_hours, start=1):
        send("create", title="A")
        send("assign", item=number, user=user)
        send("set_estimate", item=number, hours=hours)


def load(send, user="ann"):
    answer = send("load", user=user)
    assert answer.pop("ok") is True
    return answer


def test_load_sums_the_hours_of_a_user_and_rounds_the_share_down(send):
    create_estimated_items(
        send, ("ann", 1), ("ann", 1), ("bob", 2), (None, 2), ("ann", 0)
    )
    send("start", item=2)
    assert load(send, " ann ") == {"hours": 2, "count": 3, "share": 33}
    assert load(send, "bob") == {"hours": 2, "count": 1, "share": 33}


def test_load_counts_nothing_of_done_or_archived_items(send):
    create_estimated_items(
        send, ("ann", 1), ("ann", 10), ("bob", 3), ("bob", 20), ("ann", 30)
    )
    send("close", item=2)
    send("close", item=4)
    archive(send, 5)
    assert load(send) == {"hours": 1, "count": 1, "share": 25}
    send("reopen", item=2)
    assert load(send) == {"hours": 11, "count": 2, "share": 78}


@pytest.mark.parametrize("state_change", [[], ["close"]])
def test_load_share_is_100_when_there_are_no_hours(send, state_change):
    create_estimated_items(send, ("bob", 4 if state_change else 0))
    for do in state_change:
        send(do, item=1)
    assert load(send) == {"hours": 0, "count": 0, "share": 100}


def test_load_share_is_0_when_others_have_all_hours(send):
    create_estimated_items(send, ("bob", 4))
    assert load(send) == {"hours": 0, "count": 0, "share": 0}


@pytest.mark.parametrize(
    "fields, error",
    [
        ({}, "bad_value"),
        ({"user": None}, "bad_value"),
        ({"user": "  "}, "bad_value"),
        ({"user": 7}, "bad_value"),
        ({"user": "eve"}, "unknown_user"),
    ],
)
def test_load_refuses_bad_and_unknown_users(send, fields, error):
    assert send("load", **fields) == refused(error)
