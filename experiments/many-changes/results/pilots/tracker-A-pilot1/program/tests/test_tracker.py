import pytest

from tracker import Tracker, changes


@pytest.fixture
def tracker():
    return Tracker()


def run(tracker, do, **fields):
    return tracker.execute({"do": do, **fields})


def refused(error):
    return {"ok": False, "error": error}


def test_create_numbers_items_from_one(tracker):
    assert run(tracker, "create", title="a") == {"ok": True, "item": 1}
    assert run(tracker, "create", title="b") == {"ok": True, "item": 2}


def test_create_drops_surrounding_white_space(tracker):
    run(tracker, "create", title=" \t Paint the door \n")
    assert run(tracker, "show", item=1) == {
        "ok": True, "item": 1, "title": "Paint the door", "state": "open",
        "priority": 3, "labels": [], "assignee": None, "blocked_by": [],
        "parent": None, "archived": False, "estimate": 0, "sprint": None}


@pytest.mark.parametrize("title", ["", "   ", "\t\n"])
def test_create_refuses_empty_title_and_uses_no_number(tracker, title):
    assert run(tracker, "create", title=title) == refused("bad_value")
    assert run(tracker, "list") == {"ok": True, "items": []}
    assert run(tracker, "create", title="a") == {"ok": True, "item": 1}


def test_close_and_reopen(tracker):
    run(tracker, "create", title="a")
    assert run(tracker, "close", item=1) == {"ok": True}
    assert run(tracker, "show", item=1)["state"] == "done"
    assert run(tracker, "reopen", item=1) == {"ok": True}
    assert run(tracker, "show", item=1)["state"] == "open"


def test_close_refuses_done_item(tracker):
    run(tracker, "create", title="a")
    run(tracker, "close", item=1)
    assert run(tracker, "close", item=1) == refused("wrong_state")
    assert run(tracker, "show", item=1)["state"] == "done"


def test_reopen_refuses_open_item(tracker):
    run(tracker, "create", title="a")
    assert run(tracker, "reopen", item=1) == refused("wrong_state")
    assert run(tracker, "show", item=1)["state"] == "open"


@pytest.mark.parametrize("do", ["show", "start", "close", "reopen",
                                "set_priority", "journal", "edit",
                                "add_label", "remove_label", "assign",
                                "block", "unblock",
                                "set_parent", "archive", "unarchive",
                                "set_estimate", "plan", "watch", "unwatch"])
@pytest.mark.parametrize("number", [0, -1, 2])
def test_unknown_item(tracker, do, number):
    run(tracker, "create", title="a")
    answer = run(tracker, do, item=number, priority=1, title="b", label="x",
                 user="nobody", blocker=1, parent=1, hours=1,
                 role="guest", sprint="nowhere")
    assert answer == refused("unknown_item")


def test_list_shows_all_items(tracker):
    run(tracker, "create", title="a")
    run(tracker, "create", title="b")
    run(tracker, "close", item=2)
    assert run(tracker, "list") == {"ok": True, "items": [
        {"item": 1, "title": "a", "state": "open", "priority": 3},
        {"item": 2, "title": "b", "state": "done", "priority": 3},
    ]}


def test_start_moves_open_item_to_doing(tracker):
    run(tracker, "create", title="a")
    assert run(tracker, "start", item=1) == {"ok": True}
    assert run(tracker, "show", item=1)["state"] == "doing"


@pytest.mark.parametrize("before, state", [("start", "doing"), ("close", "done")])
def test_start_refuses_item_that_is_not_open(tracker, before, state):
    run(tracker, "create", title="a")
    run(tracker, before, item=1)
    assert run(tracker, "start", item=1) == refused("wrong_state")
    assert run(tracker, "show", item=1)["state"] == state


def test_close_works_on_item_in_doing(tracker):
    run(tracker, "create", title="a")
    run(tracker, "start", item=1)
    assert run(tracker, "close", item=1) == {"ok": True}
    assert run(tracker, "show", item=1)["state"] == "done"


def test_reopen_refuses_item_in_doing(tracker):
    run(tracker, "create", title="a")
    run(tracker, "start", item=1)
    assert run(tracker, "reopen", item=1) == refused("wrong_state")
    assert run(tracker, "show", item=1)["state"] == "doing"


@pytest.mark.parametrize("state, number", [("open", 1), ("doing", 2), ("done", 3)])
def test_list_shows_only_items_in_given_state(tracker, state, number):
    for title in ["a", "b", "c"]:
        run(tracker, "create", title=title)
    run(tracker, "start", item=2)
    run(tracker, "close", item=3)
    listed = run(tracker, "list", state=state)["items"]
    assert [item["item"] for item in listed] == [number]


def test_list_of_state_without_items_is_empty(tracker):
    run(tracker, "create", title="a")
    assert run(tracker, "list", state="done") == {"ok": True, "items": []}


@pytest.mark.parametrize("state", ["closed", "Open", "", None, 1, ["open"]])
def test_list_refuses_other_state_values(tracker, state):
    assert run(tracker, "list", state=state) == refused("bad_value")


def test_unknown_command(tracker):
    assert run(tracker, "delete", item=9) == refused("unknown_command")


@pytest.mark.parametrize("priority", [1, 2, 3, 4, 5])
def test_set_priority(tracker, priority):
    run(tracker, "create", title="a")
    assert run(tracker, "set_priority", item=1, priority=priority) == {"ok": True}
    assert run(tracker, "show", item=1)["priority"] == priority


@pytest.mark.parametrize("priority", [0, 6, -1, 2.5, 2.0, "2", True, None, [2]])
def test_set_priority_refuses_other_values(tracker, priority):
    run(tracker, "create", title="a")
    answer = run(tracker, "set_priority", item=1, priority=priority)
    assert answer == refused("bad_value")
    assert run(tracker, "show", item=1)["priority"] == 3


def test_set_priority_checks_value_before_item(tracker):
    assert run(tracker, "set_priority", item=1, priority=0) == refused("bad_value")


@pytest.mark.parametrize("before", ["start", "close"])
def test_set_priority_works_in_any_state(tracker, before):
    run(tracker, "create", title="a")
    run(tracker, before, item=1)
    assert run(tracker, "set_priority", item=1, priority=1) == {"ok": True}


@pytest.mark.parametrize("filters", [{}, {"state": "open"}])
def test_list_is_sorted_by_priority_then_number(tracker, filters):
    for title in ["a", "b", "c", "d"]:
        run(tracker, "create", title=title)
    run(tracker, "set_priority", item=1, priority=5)
    run(tracker, "set_priority", item=4, priority=1)
    run(tracker, "set_priority", item=3, priority=1)
    listed = run(tracker, "list", **filters)["items"]
    assert [(item["item"], item["priority"]) for item in listed] == [
        (3, 1), (4, 1), (2, 3), (1, 5)]


def entry(field, old, new, by=None):
    return {"field": field, "from": old, "to": new, "by": by}


def journal(tracker, number=1):
    return run(tracker, "journal", item=number)["entries"]


def test_creating_an_item_writes_nothing(tracker):
    run(tracker, "create", title="a")
    assert run(tracker, "journal", item=1) == {"ok": True, "entries": []}


def test_journal_lists_changes_oldest_first(tracker):
    run(tracker, "create", title="a")
    run(tracker, "start", item=1)
    run(tracker, "set_priority", item=1, priority=1)
    run(tracker, "close", item=1)
    run(tracker, "reopen", item=1)
    assert journal(tracker) == [
        entry("state", "open", "doing"), entry("priority", 3, 1),
        entry("state", "doing", "done"), entry("state", "done", "open")]


def test_journal_belongs_to_one_item(tracker):
    run(tracker, "create", title="a")
    run(tracker, "create", title="b")
    run(tracker, "start", item=2)
    assert journal(tracker, 1) == []
    assert journal(tracker, 2) == [entry("state", "open", "doing")]


def test_same_value_again_writes_nothing(tracker):
    run(tracker, "create", title="a")
    run(tracker, "set_priority", item=1, priority=3)
    assert journal(tracker) == []


def test_refused_command_writes_nothing(tracker):
    run(tracker, "create", title="a")
    run(tracker, "reopen", item=1)
    run(tracker, "set_priority", item=1, priority=9)
    assert journal(tracker) == []


def test_reading_commands_write_nothing(tracker):
    run(tracker, "create", title="a")
    for do in ["show", "list", "journal"]:
        run(tracker, do, item=1)
    assert journal(tracker) == []


def test_changes_of_one_command_are_ordered_by_field_name():
    before = {"title": "a", "state": "open", "priority": 3}
    after = {"title": "b", "state": "done", "priority": 3}
    assert changes(before, after, "ann") == [
        entry("state", "open", "done", "ann"), entry("title", "a", "b", "ann")]


@pytest.mark.parametrize("before", [None, "start", "close"])
def test_edit_changes_title_in_any_state(tracker, before):
    run(tracker, "create", title="a")
    if before:
        run(tracker, before, item=1)
    answer = run(tracker, "edit", item=1, title=" Paint both doors\n")
    assert answer == {"ok": True}
    assert run(tracker, "show", item=1)["title"] == "Paint both doors"
    assert journal(tracker)[-1] == entry("title", "a", "Paint both doors")


@pytest.mark.parametrize("title", ["", " \t\n"])
def test_edit_refuses_empty_title(tracker, title):
    run(tracker, "create", title="a")
    assert run(tracker, "edit", item=1, title=title) == refused("bad_value")
    assert run(tracker, "show", item=1)["title"] == "a"
    assert journal(tracker) == []


@pytest.mark.parametrize("do, fields", [
    ("edit", {"title": " "}),
    ("add_label", {"label": " "}),
    ("remove_label", {"label": ""}),
])
def test_empty_value_is_checked_before_item(tracker, do, fields):
    assert run(tracker, do, item=1, **fields) == refused("bad_value")


def labels(tracker):
    return run(tracker, "show", item=1)["labels"]


def test_labels_are_cleaned_and_kept_in_alphabetical_order(tracker):
    run(tracker, "create", title="a")
    for label in ["Outside", " \tdoor\n", "PAINT"]:
        assert run(tracker, "add_label", item=1, label=label) == {"ok": True}
    assert labels(tracker) == ["door", "outside", "paint"]


def test_remove_label_cleans_the_label(tracker):
    run(tracker, "create", title="a")
    run(tracker, "add_label", item=1, label="Outside")
    answer = run(tracker, "remove_label", item=1, label=" OUTSIDE ")
    assert answer == {"ok": True}
    assert labels(tracker) == []


def test_label_changes_are_journaled_only_when_something_changes(tracker):
    run(tracker, "create", title="a")
    run(tracker, "add_label", item=1, label="outside")
    assert run(tracker, "add_label", item=1, label="Outside") == {"ok": True}
    assert run(tracker, "remove_label", item=1, label="door") == {"ok": True}
    run(tracker, "remove_label", item=1, label="outside")
    assert journal(tracker) == [
        entry("labels", [], ["outside"]), entry("labels", ["outside"], [])]


@pytest.mark.parametrize("do", ["add_label", "remove_label"])
def test_empty_label_is_refused(tracker, do):
    run(tracker, "create", title="a")
    assert run(tracker, do, item=1, label="  ") == refused("bad_value")
    assert journal(tracker) == []


def test_items_do_not_share_labels(tracker):
    run(tracker, "create", title="a")
    run(tracker, "create", title="b")
    run(tracker, "add_label", item=2, label="x")
    assert labels(tracker) == []


def assignee(tracker):
    return run(tracker, "show", item=1)["assignee"]


def test_add_user_refuses_name_in_use(tracker):
    assert run(tracker, "add_user", user="ann") == {"ok": True}
    assert run(tracker, "add_user", user="ann") == refused("exists")
    assert run(tracker, "add_user", user="bob") == {"ok": True}


@pytest.mark.parametrize("before", [None, "start", "close"])
def test_assign_and_unassign_in_any_state(tracker, before):
    run(tracker, "create", title="a")
    run(tracker, "add_user", user="ann")
    if before:
        run(tracker, before, item=1)
    assert run(tracker, "assign", item=1, user="ann") == {"ok": True}
    assert assignee(tracker) == "ann"
    assert run(tracker, "assign", item=1, user=None) == {"ok": True}
    assert assignee(tracker) is None
    assert journal(tracker)[-2:] == [
        entry("assignee", None, "ann"), entry("assignee", "ann", None)]


def test_assign_refuses_unknown_user_and_changes_nothing(tracker):
    run(tracker, "create", title="a")
    run(tracker, "add_user", user="ann")
    run(tracker, "assign", item=1, user="ann")
    assert run(tracker, "assign", item=1, user="bob") == refused("unknown_user")
    assert assignee(tracker) == "ann"
    assert journal(tracker) == [entry("assignee", None, "ann")]


def test_assigning_the_same_value_again_writes_nothing(tracker):
    run(tracker, "create", title="a")
    assert run(tracker, "assign", item=1, user=None) == {"ok": True}
    assert journal(tracker) == []


def test_assign_checks_item_before_user(tracker):
    answer = run(tracker, "assign", item=1, user="nobody")
    assert answer == refused("unknown_item")


@pytest.fixture
def three(tracker):
    for title in ["a", "b", "c"]:
        run(tracker, "create", title=title)
    return tracker


def block(tracker, item, blocker):
    return run(tracker, "block", item=item, blocker=blocker)


def blocked_by(tracker, number=1):
    return run(tracker, "show", item=number)["blocked_by"]


def test_block_and_unblock_keep_numbers_in_order_and_are_journaled(three):
    assert block(three, 1, 3) == {"ok": True}
    assert block(three, 1, 2) == {"ok": True}
    assert blocked_by(three) == [2, 3]
    assert run(three, "unblock", item=1, blocker=3) == {"ok": True}
    assert blocked_by(three) == [2]
    assert journal(three) == [
        entry("blocked_by", [], [3]), entry("blocked_by", [3], [2, 3]),
        entry("blocked_by", [2, 3], [2])]


def test_blocking_twice_or_unblocking_nothing_changes_nothing(three):
    block(three, 1, 2)
    assert block(three, 1, 2) == {"ok": True}
    assert run(three, "unblock", item=1, blocker=3) == {"ok": True}
    assert journal(three) == [entry("blocked_by", [], [2])]


@pytest.mark.parametrize("do", ["block", "unblock"])
def test_block_and_unblock_refuse_unknown_blocker(three, do):
    assert run(three, do, item=1, blocker=9) == refused("unknown_item")


def test_done_item_gets_no_new_blocker(three):
    block(three, 1, 2)
    run(three, "close", item=2)
    run(three, "close", item=1)
    assert block(three, 1, 3) == refused("wrong_state")
    assert block(three, 1, 2) == {"ok": True}
    assert run(three, "unblock", item=1, blocker=2) == {"ok": True}
    assert blocked_by(three) == []


@pytest.mark.parametrize("do", ["start", "close"])
def test_blocked_item_waits_until_all_blockers_are_done(three, do):
    block(three, 1, 2)
    block(three, 1, 3)
    run(three, "close", item=2)
    assert run(three, do, item=1) == refused("blocked")
    assert run(three, "show", item=1)["state"] == "open"
    assert len(journal(three)) == 2
    run(three, "close", item=3)
    assert run(three, do, item=1) == {"ok": True}


def test_item_in_doing_can_be_blocked_and_then_not_closed(three):
    run(three, "start", item=1)
    assert block(three, 1, 2) == {"ok": True}
    assert run(three, "close", item=1) == refused("blocked")
    assert run(three, "show", item=1)["state"] == "doing"


def test_done_item_stays_done_when_its_blocker_is_reopened(three):
    block(three, 1, 2)
    run(three, "close", item=2)
    run(three, "close", item=1)
    assert run(three, "reopen", item=2) == {"ok": True}
    assert run(three, "set_priority", item=1, priority=1) == {"ok": True}
    assert run(three, "reopen", item=1) == {"ok": True}
    assert run(three, "start", item=1) == refused("blocked")


def test_wrong_state_comes_before_blocked(three):
    run(three, "start", item=1)
    block(three, 1, 2)
    assert run(three, "start", item=1) == refused("wrong_state")


@pytest.mark.parametrize("item, blocker", [(1, 1), (2, 1), (3, 1)])
def test_no_item_waits_for_itself(three, item, blocker):
    block(three, 1, 2)
    block(three, 2, 3)
    before = blocked_by(three, item)
    assert block(three, item, blocker) == refused("cycle")
    assert blocked_by(three, item) == before


def test_wrong_state_comes_before_cycle(three):
    run(three, "close", item=1)
    assert block(three, 1, 1) == refused("wrong_state")


def add_command(tracker, name, handler):
    tracker._commands[name] = handler


def test_rules_hold_for_commands_added_later(three):
    def force(command):
        three._items[1].title = "changed"
        three._items[1].state = command["state"]
        three._roles["ann"] = "member"
        return {}

    add_command(three, "force", force)
    block(three, 1, 2)
    for state in ["doing", "done"]:
        assert run(three, "force", state=state) == refused("blocked")
    shown_item = run(three, "show", item=1)
    assert (shown_item["title"], shown_item["state"]) == ("a", "open")
    assert len(journal(three)) == 1
    assert run(three, "add_user", user="ann") == {"ok": True}


def test_cycle_comes_before_blocked(three):
    def start_and_block_itself(command):
        three._items[1].state = "doing"
        three._items[1].blocked_by = [1]
        return {}

    add_command(three, "both", start_and_block_itself)
    assert run(three, "both") == refused("cycle")


def set_parent(tracker, item, parent):
    return run(tracker, "set_parent", item=item, parent=parent)


def state(tracker, number):
    return run(tracker, "show", item=number)["state"]


def states(tracker):
    return [state(tracker, number) for number in (1, 2, 3)]


@pytest.fixture
def chain(three):
    """Item 3 is a part of item 2, which is a part of item 1."""
    set_parent(three, 2, 1)
    set_parent(three, 3, 2)
    return three


def close_all(tracker):
    for number in (3, 2, 1):
        assert run(tracker, "close", item=number) == {"ok": True}


def test_set_parent_and_remove_it_are_journaled(three):
    assert set_parent(three, 2, 1) == {"ok": True}
    assert run(three, "show", item=2)["parent"] == 1
    assert set_parent(three, 2, 1) == {"ok": True}
    assert set_parent(three, 2, None) == {"ok": True}
    assert journal(three, 2) == [
        entry("parent", None, 1), entry("parent", 1, None)]


@pytest.mark.parametrize("parent", [None, 1])
def test_create_can_carry_parent(tracker, parent):
    run(tracker, "create", title="a")
    assert run(tracker, "create", title="b", parent=parent) == {
        "ok": True, "item": 2}
    assert run(tracker, "show", item=2)["parent"] == parent
    assert journal(tracker, 2) == []


def test_unknown_parent(three):
    assert set_parent(three, 1, 9) == refused("unknown_item")
    assert run(three, "create", title="d", parent=9) == refused("unknown_item")
    assert run(three, "create", title="d") == {"ok": True, "item": 4}


def test_create_checks_title_before_parent(tracker):
    answer = run(tracker, "create", title=" ", parent=9)
    assert answer == refused("bad_value")


@pytest.mark.parametrize("parent", [1, 2, 3])
def test_no_item_is_a_part_of_itself(chain, parent):
    assert set_parent(chain, 1, parent) == refused("cycle")
    assert run(chain, "show", item=1)["parent"] is None
    assert journal(chain) == []


def test_item_with_open_part_cannot_be_closed(chain):
    run(chain, "start", item=2)
    assert run(chain, "close", item=2) == refused("open_parts")
    assert state(chain, 2) == "doing"
    close_all(chain)


def test_blocked_comes_before_open_parts(chain):
    run(chain, "create", title="d")
    block(chain, 1, 4)
    assert run(chain, "close", item=1) == refused("blocked")


@pytest.mark.parametrize("number, expected", [
    (3, ["open", "open", "open"]),
    (2, ["open", "open", "done"]),
])
def test_reopening_a_part_reopens_all_above(chain, number, expected):
    close_all(chain)
    assert run(chain, "reopen", item=number) == {"ok": True}
    assert states(chain) == expected
    assert journal(chain)[-1] == entry("state", "done", "open")


def test_new_part_reopens_done_items_above(chain):
    close_all(chain)
    run(chain, "create", title="d", parent=3)
    assert states(chain) == ["open", "open", "open"]


def test_open_item_made_a_part_reopens_done_item(three):
    run(three, "close", item=1)
    assert set_parent(three, 2, 1) == {"ok": True}
    assert state(three, 1) == "open"


def test_done_part_leaves_done_item_done(three):
    run(three, "close", item=1)
    run(three, "close", item=2)
    set_parent(three, 2, 1)
    assert state(three, 1) == "done"


def test_item_in_doing_above_a_reopened_item_becomes_open(chain):
    run(chain, "start", item=1)
    run(chain, "close", item=3)
    run(chain, "close", item=2)
    run(chain, "reopen", item=3)
    assert states(chain) == ["open", "open", "open"]


def test_new_part_leaves_items_that_are_not_done_alone(chain):
    run(chain, "start", item=1)
    run(chain, "create", title="d", parent=2)
    assert state(chain, 1) == "doing"


def test_parts_rules_hold_for_commands_added_later(chain):
    def force(command):
        for number, new_state in command["states"].items():
            chain._items[number].state = new_state
        return {}

    add_command(chain, "force", force)
    assert run(chain, "force", states={1: "done"}) == refused("open_parts")
    close_all(chain)
    assert run(chain, "force", states={3: "doing"}) == {"ok": True}
    assert states(chain) == ["open", "open", "doing"]


def test_command_cannot_close_an_item_and_reopen_its_part(chain):
    def swap(command):
        chain._items[2].state = "done"
        chain._items[3].state = "open"
        return {}

    run(chain, "close", item=3)
    add_command(chain, "swap", swap)
    assert run(chain, "swap") == refused("open_parts")
    assert states(chain) == ["open", "open", "done"]


def test_blocker_reopened_by_its_part_blocks_in_the_same_command(three):
    def start_and_add_part(command):
        three._items[2].state = "doing"
        three._items[3].parent = 1
        return {}

    block(three, 2, 1)
    run(three, "close", item=1)
    add_command(three, "both", start_and_add_part)
    assert run(three, "both") == refused("blocked")
    assert states(three) == ["done", "open", "open"]


@pytest.fixture
def searchable(tracker):
    for title in ["Paint the Door", "Oil the doorbell", "Mow the lawn"]:
        run(tracker, "create", title=title)
    run(tracker, "add_user", user="ann")
    run(tracker, "assign", item=1, user="ann")
    run(tracker, "add_label", item=1, label="outside")
    run(tracker, "add_label", item=3, label="outside")
    run(tracker, "close", item=3)
    return tracker


def found(tracker, **conditions):
    answer = run(tracker, "search", **conditions)
    assert answer["ok"]
    return [item["item"] for item in answer["items"]]


@pytest.mark.parametrize("conditions, numbers", [
    ({}, [1, 2, 3]),
    ({"text": "door"}, [1, 2]),
    ({"text": "DOOR"}, [1, 2]),
    ({"text": "t the d"}, [1]),
    ({"text": " door"}, [1, 2]),
    ({"text": "door "}, []),
    ({"text": ""}, [1, 2, 3]),
    ({"label": "outside"}, [1, 3]),
    ({"label": " OutSide "}, [1, 3]),
    ({"label": "out"}, []),
    ({"state": "open"}, [1, 2]),
    ({"state": "done"}, [3]),
    ({"assignee": "ann"}, [1]),
    ({"assignee": None}, [2, 3]),
    ({"text": "door", "label": "outside", "state": "open",
      "assignee": "ann"}, [1]),
    ({"text": "door", "assignee": None}, [2]),
    ({"label": "outside", "state": "done"}, [3]),
    ({"text": "lawn", "state": "open"}, []),
])
def test_search_finds_items_meeting_all_conditions(searchable, conditions, numbers):
    assert found(searchable, **conditions) == numbers


def test_search_answers_in_the_form_and_order_of_list(searchable):
    run(searchable, "set_priority", item=2, priority=1)
    assert run(searchable, "search", text="door") == {"ok": True, "items": [
        {"item": 2, "title": "Oil the doorbell", "state": "open", "priority": 1},
        {"item": 1, "title": "Paint the Door", "state": "open", "priority": 3},
    ]}


def test_search_ignores_case_beyond_ascii(tracker):
    run(tracker, "create", title="Straße fegen")
    assert found(tracker, text="STRASSE") == [1]


@pytest.mark.parametrize("conditions, error", [
    ({"assignee": "bob"}, "unknown_user"),
    ({"assignee": "Ann"}, "unknown_user"),
    ({"state": "closed"}, "bad_value"),
    ({"state": None}, "bad_value"),
    ({"label": "  "}, "bad_value"),
    ({"assignee": "bob", "state": "closed"}, "bad_value"),
    ({"assignee": "bob", "label": ""}, "bad_value"),
])
def test_search_refuses_bad_conditions(searchable, conditions, error):
    assert run(searchable, "search", **conditions) == refused(error)


def archive(tracker, number):
    assert run(tracker, "close", item=number) == {"ok": True}
    assert run(tracker, "archive", item=number) == {"ok": True}


def everything(tracker):
    return [(run(tracker, "show", item=number), journal(tracker, number))
            for number in (1, 2, 3)]


def test_archive_and_unarchive_are_shown_and_journaled(three):
    archive(three, 1)
    assert run(three, "show", item=1)["archived"] is True
    assert journal(three)[-1] == entry("archived", False, True)
    assert run(three, "unarchive", item=1) == {"ok": True}
    assert run(three, "show", item=1)["archived"] is False
    assert state(three, 1) == "done"
    assert journal(three)[-1] == entry("archived", True, False)


@pytest.mark.parametrize("before", [None, "start"])
def test_only_done_items_can_be_archived(three, before):
    if before:
        run(three, before, item=1)
    assert run(three, "archive", item=1) == refused("wrong_state")
    assert run(three, "show", item=1)["archived"] is False


def test_unarchive_refuses_item_that_is_not_archived(three):
    assert run(three, "unarchive", item=1) == refused("wrong_state")


@pytest.mark.parametrize("do, fields", [("list", {}), ("search", {}),
                                        ("list", {"state": "done"}),
                                        ("search", {"text": "a"})])
def test_archived_item_is_in_no_list_or_search(three, do, fields):
    archive(three, 1)
    listed = run(three, do, **fields)["items"]
    assert 1 not in [item["item"] for item in listed]


def test_archived_item_keeps_its_number(three):
    archive(three, 3)
    assert run(three, "create", title="d") == {"ok": True, "item": 4}


@pytest.mark.parametrize("do, fields", [
    ("archive", {"item": 1}),
    ("start", {"item": 1}),
    ("close", {"item": 1}),
    ("reopen", {"item": 1}),
    ("set_priority", {"item": 1, "priority": 3}),
    ("edit", {"item": 1, "title": "b"}),
    ("add_label", {"item": 1, "label": "x"}),
    ("remove_label", {"item": 1, "label": "x"}),
    ("assign", {"item": 1, "user": None}),
    ("block", {"item": 1, "blocker": 2}),
    ("block", {"item": 2, "blocker": 1}),
    ("block", {"item": 1, "blocker": 1}),
    ("unblock", {"item": 1, "blocker": 2}),
    ("unblock", {"item": 2, "blocker": 1}),
    ("set_parent", {"item": 1, "parent": None}),
    ("set_parent", {"item": 2, "parent": 1}),
    ("create", {"title": "d", "parent": 1}),
    ("set_estimate", {"item": 1, "hours": 0}),
    ("plan", {"item": 1, "sprint": None}),
    ("watch", {"item": 1, "user": "ann"}),
    ("unwatch", {"item": 1, "user": "ann"}),
])
def test_command_naming_an_archived_item_is_refused(three, do, fields):
    run(three, "add_user", user="ann")
    archive(three, 1)
    before = everything(three)
    assert run(three, do, **fields) == refused("archived")
    assert everything(three) == before
    assert run(three, "create", title="d") == {"ok": True, "item": 4}


@pytest.mark.parametrize("do, fields, error", [
    ("set_priority", {"item": 1, "priority": 9}, "bad_value"),
    ("block", {"item": 1, "blocker": 9}, "unknown_item"),
    ("assign", {"item": 1, "user": "bob"}, "unknown_user"),
])
def test_errors_that_come_before_archived(three, do, fields, error):
    archive(three, 1)
    assert run(three, do, **fields) == refused(error)


@pytest.mark.parametrize("do, fields", [
    ("reopen", {"item": 3}),
    ("create", {"title": "d", "parent": 3}),
    ("create", {"title": "d", "parent": 2}),
])
def test_command_that_would_reopen_an_archived_item_is_refused(chain, do, fields):
    close_all(chain)
    assert run(chain, "archive", item=1) == {"ok": True}
    before = everything(chain)
    assert run(chain, do, **fields) == refused("archived")
    assert everything(chain) == before
    assert run(chain, "create", title="d") == {"ok": True, "item": 4}


def test_archived_comes_before_cycle_and_blocked(three):
    archive(three, 1)
    assert set_parent(three, 1, 1) == refused("archived")
    block(three, 2, 3)
    assert block(three, 3, 1) == refused("archived")


@pytest.mark.parametrize("do", ["start", "close"])
def test_archived_blocker_counts_as_done(three, do):
    block(three, 2, 1)
    archive(three, 1)
    assert run(three, do, item=2) == {"ok": True}


def test_archived_part_counts_as_done(chain):
    archive(chain, 3)
    assert run(chain, "close", item=2) == {"ok": True}


def test_commands_added_later_respect_the_archive(three):
    def rename(command):
        three._items[1].title = "changed"
        return {}

    def look(command):
        three._find(command["item"])
        return {}

    add_command(three, "rename", rename)
    add_command(three, "look", look)
    archive(three, 1)
    assert run(three, "rename") == refused("archived")
    assert run(three, "look", item=1) == refused("archived")
    assert run(three, "show", item=1)["title"] == "a"


def set_estimate(tracker, item, hours):
    return run(tracker, "set_estimate", item=item, hours=hours)


def load(tracker, user="ann"):
    return run(tracker, "load", user=user)


def loaded(hours, count):
    return {"ok": True, "hours": hours, "count": count}


@pytest.mark.parametrize("before", [None, "start", "close"])
def test_set_estimate_in_any_state_is_shown_and_journaled(three, before):
    if before:
        run(three, before, item=1)
    assert set_estimate(three, 1, 5) == {"ok": True}
    assert run(three, "show", item=1)["estimate"] == 5
    assert journal(three)[-1] == entry("estimate", 0, 5)
    assert set_estimate(three, 1, 0) == {"ok": True}
    assert journal(three)[-1] == entry("estimate", 5, 0)


@pytest.mark.parametrize("hours", [-1, 2.5, 2.0, "2", True, None, [2]])
def test_set_estimate_refuses_other_values(three, hours):
    assert set_estimate(three, 1, hours) == refused("bad_value")
    assert run(three, "show", item=1)["estimate"] == 0
    assert journal(three) == []


def test_set_estimate_checks_value_before_item(tracker):
    assert set_estimate(tracker, 1, -1) == refused("bad_value")


@pytest.fixture
def assigned(three):
    """Ann has all three items, with estimates of 1, 2 and 4 hours."""
    run(three, "add_user", user="ann")
    for number, hours in [(1, 1), (2, 2), (3, 4)]:
        run(three, "assign", item=number, user="ann")
        set_estimate(three, number, hours)
    return three


def test_load_sums_and_counts_items_that_are_not_done(assigned):
    run(assigned, "start", item=2)
    assert load(assigned) == loaded(7, 3)
    run(assigned, "close", item=3)
    assert load(assigned) == loaded(3, 2)


def test_load_counts_only_items_of_that_user(assigned):
    run(assigned, "add_user", user="bob")
    run(assigned, "assign", item=1, user="bob")
    run(assigned, "assign", item=2, user=None)
    assert load(assigned) == loaded(4, 1)
    assert load(assigned, "bob") == loaded(1, 1)


def test_load_counts_items_without_estimate(assigned):
    set_estimate(assigned, 1, 0)
    assert load(assigned) == loaded(6, 3)


def test_load_leaves_out_archived_items(assigned):
    archive(assigned, 1)
    assert load(assigned) == loaded(6, 2)


def test_load_of_user_without_items_is_zero(tracker):
    run(tracker, "add_user", user="ann")
    assert load(tracker) == loaded(0, 0)


@pytest.mark.parametrize("user", ["bob", "Ann", None])
def test_load_refuses_unknown_user(assigned, user):
    assert load(assigned, user) == refused("unknown_user")


@pytest.fixture
def protected(three):
    """Ann is a member, Gus a guest, and protection is on."""
    run(three, "add_user", user="ann")
    run(three, "add_user", user="gus")
    run(three, "set_role", user="gus", role="guest")
    run(three, "add_sprint", sprint="may", capacity=40)
    assert run(three, "protect", on=True) == {"ok": True}
    return three


WRITING = [
    ("start", {"item": 1}),
    ("close", {"item": 1}),
    ("reopen", {"item": 1}),
    ("set_priority", {"item": 1, "priority": 1}),
    ("edit", {"item": 1, "title": "b"}),
    ("add_label", {"item": 1, "label": "x"}),
    ("remove_label", {"item": 1, "label": "x"}),
    ("add_user", {"user": "bob"}),
    ("assign", {"item": 1, "user": "ann"}),
    ("block", {"item": 1, "blocker": 2}),
    ("unblock", {"item": 1, "blocker": 2}),
    ("set_parent", {"item": 1, "parent": 2}),
    ("archive", {"item": 1}),
    ("unarchive", {"item": 1}),
    ("set_estimate", {"item": 1, "hours": 1}),
    ("set_role", {"user": "gus", "role": "member"}),
    ("protect", {"on": False}),
    ("set_limit", {"user": "ann", "limit": 1}),
    ("add_sprint", {"sprint": "june", "capacity": 1}),
    ("plan", {"item": 1, "sprint": "may"}),
    ("watch", {"item": 1, "user": "ann"}),
    ("unwatch", {"item": 1, "user": "ann"}),
]
READING = [("show", {"item": 1}), ("journal", {"item": 1}), ("list", {}),
           ("search", {}), ("load", {"user": "ann"}),
           ("sprint", {"sprint": "may"}), ("inbox", {"user": "ann"})]
NO_MEMBER = [{}, {"by": None}, {"by": "gus"}, {"by": "bob"}, {"by": "Ann"},
             {"by": 1}, {"by": ["ann"]}]


@pytest.mark.parametrize("do, fields", WRITING)
@pytest.mark.parametrize("by", NO_MEMBER)
def test_protection_refuses_changes_by_others_than_members(protected, do, fields, by):
    before = everything(protected)
    assert run(protected, do, **fields, **by) == refused("not_allowed")
    assert everything(protected) == before


@pytest.mark.parametrize("do, fields", WRITING)
def test_protection_lets_members_change(protected, do, fields):
    answer = run(protected, do, **fields, by="ann")
    assert answer.get("error") != "not_allowed"


@pytest.mark.parametrize("do, fields", READING)
def test_protection_lets_anyone_read(protected, do, fields):
    assert run(protected, do, **fields)["ok"]
    assert run(protected, do, **fields, by="gus")["ok"]


@pytest.mark.parametrize("by", ["ann", "gus"])
def test_members_and_guests_may_create(protected, by):
    assert run(protected, "create", title="d", by=by) == {"ok": True, "item": 4}


@pytest.mark.parametrize("by", [{}, {"by": None}, {"by": "bob"}])
def test_create_needs_a_user_while_protected(protected, by):
    assert run(protected, "create", title="d", **by) == refused("not_allowed")


@pytest.mark.parametrize("do, fields", [
    ("set_priority", {"item": 1, "priority": 9}),
    ("start", {"item": 9}),
    ("set_role", {"user": "bob", "role": "boss"}),
    ("protect", {"on": "no"}),
    ("create", {"title": " "}),
])
def test_not_allowed_comes_before_other_errors(protected, do, fields):
    assert run(protected, do, **fields) == refused("not_allowed")


def test_unknown_command_comes_before_not_allowed(protected):
    assert run(protected, "delete") == refused("unknown_command")


def test_protection_can_be_switched_off(protected):
    assert run(protected, "protect", on=False, by="ann") == {"ok": True}
    assert run(protected, "start", item=1) == {"ok": True}


def test_by_is_not_checked_while_protection_is_off(three):
    assert run(three, "start", item=1, by="nobody") == {"ok": True}
    assert journal(three) == [entry("state", "open", "doing", "nobody")]


def test_guest_made_member_again_may_change(protected):
    run(protected, "set_role", user="gus", role="member", by="ann")
    assert run(protected, "start", item=1, by="gus") == {"ok": True}


@pytest.mark.parametrize("role", ["admin", "Guest", "", None, 1, ["guest"]])
def test_set_role_refuses_other_roles(tracker, role):
    answer = run(tracker, "set_role", user="bob", role=role)
    assert answer == refused("bad_value")


def test_set_role_refuses_unknown_user(tracker):
    answer = run(tracker, "set_role", user="bob", role="guest")
    assert answer == refused("unknown_user")


@pytest.mark.parametrize("on", [None, 0, 1, "true"])
def test_protect_refuses_other_values(tracker, on):
    assert run(tracker, "protect", on=on) == refused("bad_value")
    assert run(tracker, "create", title="a") == {"ok": True, "item": 1}


def test_every_entry_of_a_command_carries_its_by(protected):
    run(protected, "set_parent", item=2, parent=1, by="ann")
    run(protected, "close", item=2, by="ann")
    run(protected, "close", item=1, by="ann")
    run(protected, "create", title="d", parent=2, by="gus")
    for number in (1, 2):
        assert journal(protected, number)[-1] == entry(
            "state", "done", "open", "gus")


def test_protection_applies_to_commands_added_later(protected):
    add_command(protected, "force", lambda command: {})
    assert run(protected, "force", by="gus") == refused("not_allowed")
    assert run(protected, "force", by="ann") == {"ok": True}


def test_refused_command_takes_back_roles_and_protection(three):
    def force(command):
        three._protected = True
        three._items[1].blocked_by = [1]
        return {}

    add_command(three, "force", force)
    assert run(three, "force") == refused("cycle")
    assert run(three, "start", item=2) == {"ok": True}


def set_limit(tracker, limit, user="ann"):
    return run(tracker, "set_limit", user=user, limit=limit)


@pytest.fixture
def limited(assigned):
    """Ann has all three items and may have one of them in doing."""
    assert set_limit(assigned, 1) == {"ok": True}
    return assigned


def test_start_beyond_the_limit_is_refused_and_changes_nothing(limited):
    assert run(limited, "start", item=1) == {"ok": True}
    before = everything(limited)
    assert run(limited, "start", item=2) == refused("too_much_work")
    assert everything(limited) == before


def test_limit_of_zero_lets_nothing_be_started(limited):
    set_limit(limited, 0)
    assert run(limited, "start", item=1) == refused("too_much_work")
    assert run(limited, "close", item=1) == {"ok": True}


def test_there_is_no_limit_at_the_start_or_after_null(assigned):
    assert run(assigned, "start", item=1) == {"ok": True}
    assert run(assigned, "start", item=2) == {"ok": True}
    set_limit(assigned, 0)
    assert set_limit(assigned, None) == {"ok": True}
    assert run(assigned, "start", item=3) == {"ok": True}


def test_limit_counts_only_items_of_that_user(limited):
    run(limited, "add_user", user="bob")
    run(limited, "assign", item=2, user="bob")
    run(limited, "assign", item=3, user=None)
    for number in (1, 2, 3):
        assert run(limited, "start", item=number) == {"ok": True}


def test_assigning_an_item_in_doing_respects_the_limit(limited):
    run(limited, "assign", item=2, user=None)
    run(limited, "start", item=1)
    run(limited, "start", item=2)
    answer = run(limited, "assign", item=2, user="ann")
    assert answer == refused("too_much_work")
    assert run(limited, "show", item=2)["assignee"] is None


def test_limit_below_the_present_number_changes_no_item(assigned):
    for number in (1, 2):
        run(assigned, "start", item=number)
    before = everything(assigned)
    assert set_limit(assigned, 0) == {"ok": True}
    assert everything(assigned) == before
    # Commands that do not raise the number stay possible.
    assert run(assigned, "assign", item=1, user="ann") == {"ok": True}
    assert run(assigned, "edit", item=1, title="d") == {"ok": True}
    assert run(assigned, "close", item=1) == {"ok": True}
    assert run(assigned, "start", item=3) == refused("too_much_work")


@pytest.mark.parametrize("limit", [-1, 1.5, 1.0, "1", True, False, [1]])
def test_set_limit_refuses_other_values(limited, limit):
    assert set_limit(limited, limit) == refused("bad_value")
    run(limited, "start", item=1)
    assert run(limited, "start", item=2) == refused("too_much_work")


@pytest.mark.parametrize("user", ["bob", None])
def test_set_limit_refuses_unknown_user(tracker, user):
    assert set_limit(tracker, 1, user) == refused("unknown_user")


def test_set_limit_checks_value_before_user(tracker):
    assert set_limit(tracker, -1, "bob") == refused("bad_value")


@pytest.mark.parametrize("link, value, new_state, error", [
    ("blocked_by", [3], "doing", "blocked"),
    ("parent", 1, "done", "open_parts"),
])
def test_other_rules_come_before_too_much_work(limited, link, value, new_state,
                                               error):
    def force(command):
        # Item 1 gets the state that breaks the other rule; 2 and 3 exceed the limit.
        setattr(limited._items[1 if link == "blocked_by" else 2], link, value)
        limited._items[1].state = new_state
        limited._items[2].state = "doing"
        limited._items[3].state = "doing"
        return {}

    add_command(limited, "force", force)
    assert run(limited, "force") == refused(error)


def test_limit_holds_for_commands_added_later(limited):
    def force(command):
        for number in command["numbers"]:
            limited._items[number].state = "doing"
        return {}

    def swap(command):
        limited._items[1].state = "open"
        limited._items[2].state = "doing"
        return {}

    add_command(limited, "force", force)
    add_command(limited, "swap", swap)
    assert run(limited, "force", numbers=[1, 2]) == refused("too_much_work")
    assert states(limited) == ["open", "open", "open"]
    assert run(limited, "force", numbers=[1]) == {"ok": True}
    assert run(limited, "swap") == {"ok": True}


def test_refused_command_takes_back_limits(limited):
    def force(command):
        limited._limits.clear()
        limited._items[1].blocked_by = [1]
        return {}

    add_command(limited, "force", force)
    assert run(limited, "force") == refused("cycle")
    run(limited, "start", item=1)
    assert run(limited, "start", item=2) == refused("too_much_work")


def merge(tracker, item=1, into=2, **fields):
    return run(tracker, "merge", item=item, into=into, **fields)


@pytest.fixture
def four(tracker):
    """Items 1 to 4, all open and without links."""
    for title in "abcd":
        run(tracker, "create", title=title)
    return tracker


def show(tracker, number):
    return run(tracker, "show", item=number)


def snapshot(tracker):
    """All items and their journals."""
    return [(show(tracker, number), run(tracker, "journal", item=number))
            for number in (1, 2, 3, 4)]


def assert_merge_refused(tracker, error, item=1, into=2):
    before = snapshot(tracker)
    assert merge(tracker, item, into) == refused(error)
    assert snapshot(tracker) == before


def test_merge_adds_labels_and_closes_item(four):
    for number, label in [(1, "z"), (1, "b"), (2, "b"), (2, "m")]:
        run(four, "add_label", item=number, label=label)
    assert merge(four) == {"ok": True}
    assert show(four, 2)["labels"] == ["b", "m", "z"]
    assert show(four, 2)["state"] == "open"
    assert show(four, 1)["labels"] == ["b", "z"]
    assert show(four, 1)["state"] == "done"


@pytest.mark.parametrize("number", [1, 2])
def test_merge_works_on_items_in_doing(four, number):
    run(four, "start", item=number)
    assert merge(four) == {"ok": True}
    assert show(four, 1)["state"] == "done"


def test_merge_moves_parts_including_done_ones(four):
    run(four, "set_parent", item=3, parent=1)
    run(four, "set_parent", item=4, parent=1)
    run(four, "close", item=4)
    assert merge(four) == {"ok": True}
    assert [show(four, n)["parent"] for n in (3, 4)] == [2, 2]
    assert run(four, "close", item=2) == refused("open_parts")


def test_merge_leaves_the_parent_of_the_item(four):
    run(four, "set_parent", item=1, parent=2)
    assert merge(four) == {"ok": True}
    assert show(four, 1)["parent"] == 2


def test_merge_moves_waiting_items_and_clears_own_blockers(four):
    run(four, "block", item=3, blocker=1)
    run(four, "block", item=3, blocker=2)
    run(four, "block", item=4, blocker=1)
    run(four, "block", item=1, blocker=2)
    assert merge(four) == {"ok": True}
    assert [show(four, n)["blocked_by"] for n in (1, 3, 4)] == [[], [2], [2]]
    assert run(four, "journal", item=3)["entries"][-1] == {
        "field": "blocked_by", "from": [1, 2], "to": [2], "by": None}


@pytest.mark.parametrize("links", [
    [("block", 2, 1)],
    [("block", 3, 1), ("block", 2, 3)],
    [("set_parent", 2, 1)],
    [("set_parent", 3, 1), ("set_parent", 2, 3)],
])
def test_merge_refuses_a_cycle(four, links):
    for do, item, other in links:
        run(four, do, item=item, blocker=other, parent=other)
    assert_merge_refused(four, "cycle")


@pytest.mark.parametrize("number", [1, 2])
def test_merge_refuses_done_items(four, number):
    run(four, "close", item=number)
    assert_merge_refused(four, "wrong_state")


@pytest.mark.parametrize("number", [1, 2, 9])
def test_merge_refuses_the_same_item_twice(four, number):
    assert merge(four, number, number) == refused("bad_value")


@pytest.mark.parametrize("item, into", [(9, 2), (1, 9)])
def test_merge_refuses_unknown_items(four, item, into):
    assert_merge_refused(four, "unknown_item", item, into)


@pytest.mark.parametrize("number", [1, 2])
def test_merge_refuses_archived_items(four, number):
    run(four, "close", item=number)
    run(four, "archive", item=number)
    assert_merge_refused(four, "archived")


@pytest.mark.parametrize("do", ["set_parent", "block"])
def test_merge_refuses_to_change_an_archived_item(four, do):
    run(four, do, item=3, parent=1, blocker=1)
    run(four, "close", item=1)
    run(four, "close", item=3)
    run(four, "archive", item=3)
    run(four, "reopen", item=1)
    assert_merge_refused(four, "archived")


def test_merge_is_for_members_only_while_protected(four):
    for name, role in [("ann", "member"), ("gus", "guest")]:
        run(four, "add_user", user=name)
        run(four, "set_role", user=name, role=role)
    run(four, "protect", on=True, by="ann")
    assert merge(four, by="gus") == refused("not_allowed")
    assert merge(four, by="ann") == {"ok": True}


def bulk(tracker, items, do, by=None, **fields):
    extra = {} if by is None else {"by": by}
    return run(tracker, "bulk", items=items, change={"do": do, **fields}, **extra)


def refused_for(error, item):
    return {"ok": False, "error": error, "item": item}


def test_bulk_gives_the_change_for_every_item(four):
    assert bulk(four, [3, 1], "set_priority", priority=1) == {"ok": True}
    assert [show(four, n)["priority"] for n in (1, 2, 3, 4)] == [1, 3, 1, 3]
    assert journal(four, 1) == [entry("priority", 3, 1)]
    assert journal(four, 3) == [entry("priority", 3, 1)]


def test_bulk_follows_the_order_of_items(chain):
    assert bulk(chain, [1, 2, 3], "close") == refused_for("open_parts", 1)
    assert bulk(chain, [3, 2, 1], "close") == {"ok": True}
    assert states(chain) == ["done", "done", "done"]


def test_bulk_journals_each_change_on_its_own(three):
    block(three, 2, 1)
    assert bulk(three, [1, 1], "set_estimate", hours=2) == {"ok": True}
    assert journal(three, 1) == [entry("estimate", 0, 2)]
    set_parent(three, 3, 1)
    run(three, "close", item=3)
    run(three, "close", item=1)
    assert bulk(three, [3], "reopen") == {"ok": True}
    assert journal(three, 1)[-1] == entry("state", "done", "open")


def test_bulk_item_replaces_one_in_the_change(three):
    assert bulk(three, [2], "start", item=1) == {"ok": True}
    assert states(three) == ["open", "doing", "open"]


def test_bulk_without_items_changes_nothing(three):
    assert bulk(three, [], "close") == {"ok": True}
    assert states(three) == ["open", "open", "open"]


@pytest.mark.parametrize("items, do, fields, error, number", [
    ([1, 9], "close", {}, "unknown_item", 9),
    ([1, 1], "close", {}, "wrong_state", 1),
    ([2, 3], "set_priority", {"priority": 9}, "bad_value", 2),
    ([1, 2], "assign", {"user": "bob"}, "unknown_user", 1),
    ([1, 2], "block", {"blocker": 2}, "cycle", 2),
    ([2, 1], "merge", {"into": 1}, "bad_value", 1),
])
def test_refused_bulk_changes_nothing(three, items, do, fields, error, number):
    before = everything(three)
    assert bulk(three, items, do, **fields) == refused_for(error, number)
    assert everything(three) == before


def test_refused_bulk_keeps_limits_and_archive(limited):
    before = everything(limited)
    assert bulk(limited, [1, 2], "start") == refused_for("too_much_work", 2)
    assert everything(limited) == before
    archive(limited, 3)
    before = everything(limited)
    assert bulk(limited, [1, 3], "edit", title="x") == refused_for("archived", 3)
    assert everything(limited) == before
    assert bulk(limited, [3], "unarchive") == {"ok": True}


@pytest.mark.parametrize("change", [
    {"do": "show"}, {"do": "journal"}, {"do": "list"}, {"do": "search"},
    {"do": "load"}, {"do": "create", "title": "d"},
    {"do": "add_user", "user": "bob"}, {"do": "set_role"}, {"do": "protect"},
    {"do": "set_limit"}, {"do": "add_sprint"}, {"do": "sprint"}, {"do": "close_sprint"}, {"do": "bulk"}, {"do": "delete"}, {"do": ["close"]},
    {"do": "inbox", "user": "ann"},
    {}, None, "close",
])
@pytest.mark.parametrize("items", [[1], []])
def test_bulk_refuses_other_changes(three, change, items):
    answer = run(three, "bulk", items=items, change=change)
    assert answer == refused("bad_value")


@pytest.mark.parametrize("items", [None, 1, "12", {"1": 2}])
def test_bulk_refuses_items_that_are_not_a_list(three, items):
    answer = run(three, "bulk", items=items, change={"do": "close"})
    assert answer == refused("bad_value")


def test_by_of_bulk_counts_for_all(protected):
    change = {"do": "start", "by": "ann"}
    for by in ({}, {"by": "gus"}):
        answer = run(protected, "bulk", items=[1], change=change, **by)
        assert answer == refused("not_allowed")
    change["by"] = "gus"
    answer = run(protected, "bulk", items=[1, 2], change=change, by="ann")
    assert answer == {"ok": True}
    for number in (1, 2):
        assert journal(protected, number)[-1] == entry(
            "state", "open", "doing", "ann")


def test_bulk_takes_commands_added_later(three):
    def rename(command):
        three._find(command["item"]).title = "changed"
        return {"extra": 1}

    add_command(three, "rename", rename)
    assert bulk(three, [1, 2], "rename") == {"ok": True}
    assert show(three, 2)["title"] == "changed"


def test_guests_may_give_in_bulk_what_they_may_give_singly(protected, monkeypatch):
    monkeypatch.setattr("tracker.GUEST_COMMANDS", ("create", "touch"))
    add_command(protected, "touch", lambda command: {})
    assert bulk(protected, [1], "touch", by="gus") == {"ok": True}
    assert bulk(protected, [1], "close", by="gus") == refused("not_allowed")


def plan(tracker, item, sprint="may"):
    return run(tracker, "plan", item=item, sprint=sprint)


def add_sprint(tracker, capacity, sprint="may"):
    return run(tracker, "add_sprint", sprint=sprint, capacity=capacity)


def in_sprint(tracker, sprint="may"):
    answer = run(tracker, "sprint", sprint=sprint)
    return [item["item"] for item in answer["items"]], answer["hours"]


@pytest.fixture
def sprinted(assigned):
    """Items of 1, 2 and 4 hours; 1 and 2 are in a sprint with room for 3."""
    assert add_sprint(assigned, 3) == {"ok": True}
    assert plan(assigned, 1) == {"ok": True}
    assert plan(assigned, 2) == {"ok": True}
    return assigned


def test_sprint_answers_with_its_items_and_hours(sprinted):
    run(sprinted, "set_priority", item=2, priority=1)
    run(sprinted, "close", item=1)
    assert run(sprinted, "sprint", sprint="may") == {"ok": True, "hours": 3, "items": [
        {"item": 2, "title": "b", "state": "open", "priority": 1},
        {"item": 1, "title": "a", "state": "done", "priority": 3}]}


def test_empty_sprint(tracker):
    add_sprint(tracker, 0)
    assert in_sprint(tracker) == ([], 0)


def test_plan_is_shown_and_journaled_and_null_removes_it(sprinted):
    assert show(sprinted, 1)["sprint"] == "may"
    assert journal(sprinted)[-1] == entry("sprint", None, "may")
    assert plan(sprinted, 1, None) == {"ok": True}
    assert show(sprinted, 1)["sprint"] is None
    assert journal(sprinted)[-1] == entry("sprint", "may", None)
    assert in_sprint(sprinted) == ([2], 2)


@pytest.mark.parametrize("capacity", [-1, 1.5, 1.0, "1", True, None])
def test_add_sprint_refuses_other_capacities(tracker, capacity):
    assert add_sprint(tracker, capacity) == refused("bad_value")
    assert run(tracker, "sprint", sprint="may") == refused("unknown_sprint")


def test_null_names_no_sprint(tracker):
    assert add_sprint(tracker, 1, None) == refused("bad_value")


def test_add_sprint_refuses_name_in_use_after_bad_value(tracker):
    add_sprint(tracker, 1)
    assert add_sprint(tracker, 2) == refused("exists")
    assert add_sprint(tracker, -1) == refused("bad_value")


@pytest.mark.parametrize("sprint", ["june", None])
def test_sprint_refuses_unknown_sprint(sprinted, sprint):
    assert run(sprinted, "sprint", sprint=sprint) == refused("unknown_sprint")


def test_plan_refuses_unknown_sprint_after_item_and_before_archived(sprinted):
    assert plan(sprinted, 9, "june") == refused("unknown_item")
    assert plan(sprinted, 1, "june") == refused("unknown_sprint")
    archive(sprinted, 1)
    assert plan(sprinted, 1, "june") == refused("unknown_sprint")


def test_plan_beyond_capacity_is_refused_and_changes_nothing(sprinted):
    before = everything(sprinted)
    assert plan(sprinted, 3) == refused("sprint_full")
    assert everything(sprinted) == before


def test_estimate_cannot_overfill_a_sprint(sprinted):
    assert set_estimate(sprinted, 1, 2) == refused("sprint_full")
    assert set_estimate(sprinted, 1, 0) == {"ok": True}


def test_unarchive_cannot_overfill_a_sprint(sprinted):
    archive(sprinted, 1)
    assert in_sprint(sprinted) == ([2], 2)
    assert set_estimate(sprinted, 2, 3) == {"ok": True}
    assert run(sprinted, "unarchive", item=1) == refused("sprint_full")


def test_overfull_sprint_may_shrink_or_stay(sprinted):
    archive(sprinted, 1)
    set_estimate(sprinted, 2, 3)
    add_sprint(sprinted, 9, "june")
    plan(sprinted, 3, "june")

    def shrink_capacity(command):
        sprinted._capacities["may"] = 0
        return {}

    add_command(sprinted, "shrink", shrink_capacity)
    assert run(sprinted, "shrink") == {"ok": True}
    assert plan(sprinted, 2) == {"ok": True}
    assert run(sprinted, "edit", item=2, title="z") == {"ok": True}
    assert set_estimate(sprinted, 2, 4) == refused("sprint_full")
    assert set_estimate(sprinted, 2, 1) == {"ok": True}


def test_capacity_holds_for_bulk_and_commands_added_later(sprinted):
    plan(sprinted, 1, None)
    plan(sprinted, 2, None)
    assert bulk(sprinted, [1, 2, 3], "plan", sprint="may") == refused_for(
        "sprint_full", 3)
    assert in_sprint(sprinted) == ([], 0)

    def force(command):
        sprinted._items[3].sprint = "may"
        return {}

    add_command(sprinted, "force", force)
    assert run(sprinted, "force") == refused("sprint_full")


def test_too_much_work_comes_before_sprint_full(sprinted):
    set_limit(sprinted, 0)

    def force(command):
        sprinted._items[3].sprint = "may"
        sprinted._items[3].state = "doing"
        return {}

    add_command(sprinted, "force", force)
    assert run(sprinted, "force") == refused("too_much_work")


def test_refused_command_takes_back_sprints(sprinted):
    def force(command):
        sprinted._capacities.clear()
        sprinted._items[1].blocked_by = [1]
        return {}

    add_command(sprinted, "force", force)
    assert run(sprinted, "force") == refused("cycle")
    assert plan(sprinted, 3) == refused("sprint_full")


def close_sprint(tracker, sprint="may", into="june"):
    return run(tracker, "close_sprint", sprint=sprint, into=into)


@pytest.fixture
def two_sprints(sprinted):
    """Item 1 is done and item 2 open in "may"; "june" has room for 2 hours."""
    run(sprinted, "close", item=1)
    add_sprint(sprinted, 2, "june")
    return sprinted


@pytest.mark.parametrize("into", ["june", None])
def test_close_sprint_moves_items_that_are_not_done(two_sprints, into):
    assert close_sprint(two_sprints, into=into) == {"ok": True}
    assert show(two_sprints, 1)["sprint"] == "may"
    assert show(two_sprints, 2)["sprint"] == into
    assert journal(two_sprints, 2)[-1] == entry("sprint", "may", into)
    assert in_sprint(two_sprints) == ([1], 1)


def test_close_sprint_moves_items_in_doing_and_keeps_archived(two_sprints):
    run(two_sprints, "start", item=2)
    archive_done = run(two_sprints, "archive", item=1)
    assert archive_done == {"ok": True}
    assert close_sprint(two_sprints) == {"ok": True}
    assert show(two_sprints, 1)["sprint"] == "may"
    assert show(two_sprints, 2)["sprint"] == "june"


@pytest.mark.parametrize("sprint", ["may", "nowhere"])
def test_close_sprint_refuses_the_same_sprint_twice(two_sprints, sprint):
    assert close_sprint(two_sprints, sprint, sprint) == refused("bad_value")


@pytest.mark.parametrize("sprint, into", [
    ("nowhere", "june"), ("may", "nowhere"), (None, "june"), (None, None)])
def test_close_sprint_refuses_unknown_sprints(two_sprints, sprint, into):
    before = everything(two_sprints)
    assert close_sprint(two_sprints, sprint, into) == refused("unknown_sprint")
    assert everything(two_sprints) == before


def test_closed_sprint_is_unknown_but_answers_and_keeps_its_name(two_sprints):
    close_sprint(two_sprints)
    unknown = refused("unknown_sprint")
    assert plan(two_sprints, 3, "may") == unknown
    assert close_sprint(two_sprints, "may", None) == unknown
    assert close_sprint(two_sprints, "june", "may") == unknown
    assert bulk(two_sprints, [3], "plan", sprint="may") == refused_for(
        "unknown_sprint", 3)
    assert in_sprint(two_sprints) == ([1], 1)
    assert add_sprint(two_sprints, 5) == refused("exists")


def test_close_sprint_beyond_capacity_leaves_the_sprint_open(two_sprints):
    set_estimate(two_sprints, 2, 1)
    assert set_estimate(two_sprints, 3, 2) == {"ok": True}
    assert plan(two_sprints, 3, "june") == {"ok": True}
    before = everything(two_sprints)
    assert close_sprint(two_sprints) == refused("sprint_full")
    assert everything(two_sprints) == before
    assert plan(two_sprints, 2, "may") == {"ok": True}


def test_closed_sprint_keeps_its_capacity(two_sprints):
    close_sprint(two_sprints)
    assert set_estimate(two_sprints, 1, 4) == refused("sprint_full")


def test_protection_lets_only_members_close_sprints(two_sprints):
    run(two_sprints, "add_user", user="gus")
    run(two_sprints, "set_role", user="gus", role="guest")
    run(two_sprints, "protect", on=True, by="ann")
    answer = run(two_sprints, "close_sprint", sprint="may", into=None, by="gus")
    assert answer == refused("not_allowed")


def watch(tracker, item=1, user="ann", **fields):
    return run(tracker, "watch", item=item, user=user, **fields)


def unwatch(tracker, item=1, user="ann"):
    return run(tracker, "unwatch", item=item, user=user)


def inbox(tracker, user="ann"):
    return run(tracker, "inbox", user=user)["notices"]


def notice(item, field="state"):
    return {"item": item, "field": field}


@pytest.fixture
def watched(three):
    """Ann watches all three items; Bob watches none."""
    run(three, "add_user", user="ann")
    run(three, "add_user", user="bob")
    for number in (1, 2, 3):
        assert watch(three, number) == {"ok": True}
    return three


def test_inbox_lists_entries_of_watched_items_oldest_first(watched):
    run(watched, "start", item=2)
    run(watched, "set_priority", item=1, priority=1, by="bob")
    assert run(watched, "inbox", user="ann") == {
        "ok": True, "notices": [notice(2), notice(1, "priority")]}
    assert inbox(watched) == [notice(2), notice(1, "priority")]
    assert inbox(watched, "bob") == []


def test_own_commands_give_no_notices_but_others_watching_get_them(watched):
    watch(watched, user="bob")
    run(watched, "start", item=1, by="ann")
    assert inbox(watched) == []
    assert inbox(watched, "bob") == [notice(1)]


def test_only_entries_written_while_watching_give_notices(watched):
    run(watched, "start", item=1)
    watch(watched, user="bob")
    run(watched, "close", item=1)
    assert unwatch(watched, user="bob") == {"ok": True}
    run(watched, "reopen", item=1)
    assert inbox(watched, "bob") == [notice(1)]


def test_watching_twice_and_unwatching_twice_change_nothing(watched):
    assert watch(watched) == {"ok": True}
    run(watched, "start", item=1)
    assert inbox(watched) == [notice(1)]
    assert unwatch(watched) == {"ok": True}
    assert unwatch(watched) == {"ok": True}
    assert unwatch(watched, user="bob") == {"ok": True}
    run(watched, "close", item=1)
    assert inbox(watched) == [notice(1)]
    assert journal(watched) == [
        entry("state", "open", "doing"), entry("state", "doing", "done")]


@pytest.mark.parametrize("do, fields", [
    ("watch", {"item": 1}), ("unwatch", {"item": 1}), ("inbox", {})])
@pytest.mark.parametrize("user", ["cy", None])
def test_watching_commands_refuse_unknown_users(watched, do, fields, user):
    answer = run(watched, do, user=user, **fields)
    assert answer == refused("unknown_user")


def test_one_command_on_several_items_gives_notices_by_item_number(watched):
    set_parent(watched, 1, 3)
    set_parent(watched, 2, 3)
    run(watched, "close", item=1)
    run(watched, "close", item=2)
    run(watched, "close", item=3)
    seen = len(inbox(watched))
    run(watched, "reopen", item=2)
    assert inbox(watched)[seen:] == [notice(2), notice(3)]


def test_bulk_gives_notices_by_item_number(watched):
    change = {"do": "start"}
    assert run(watched, "bulk", items=[3, 1, 2], change=change) == {"ok": True}
    assert inbox(watched) == [notice(1), notice(2), notice(3)]


def test_refused_bulk_gives_no_notices(watched):
    answer = run(watched, "bulk", items=[1, 9], change={"do": "start"})
    assert answer == refused_for("unknown_item", 9)
    assert inbox(watched) == []


def test_bulk_can_watch_and_is_taken_back_when_refused(watched):
    change = {"do": "watch", "user": "bob"}
    answer = run(watched, "bulk", items=[1, 9], change=change)
    assert answer == refused_for("unknown_item", 9)
    run(watched, "start", item=1)
    assert inbox(watched, "bob") == []
    assert run(watched, "bulk", items=[2], change=change) == {"ok": True}
    run(watched, "start", item=2)
    assert inbox(watched, "bob") == [notice(2)]


def test_creating_a_part_tells_watchers_of_what_it_reopens(watched):
    run(watched, "close", item=1, by="ann")
    run(watched, "create", title="d", parent=1)
    assert inbox(watched) == [notice(1)]


def with_ann(tracker, *titles):
    """A user ann who is assigned one new item for each title."""
    run(tracker, "add_user", user="ann")
    for title in titles:
        number = run(tracker, "create", title=title)["item"]
        run(tracker, "assign", item=number, user="ann")


def assignee_of(tracker, number):
    return run(tracker, "show", item=number)["assignee"]


def test_remove_user_unassigns_items_in_every_state_and_journals_it(tracker):
    with_ann(tracker, "open", "doing", "done")
    run(tracker, "start", item=2)
    run(tracker, "close", item=3)
    assert run(tracker, "remove_user", user="ann", by="bob") == {"ok": True}
    for number in (1, 2, 3):
        assert assignee_of(tracker, number) is None
        assert run(tracker, "journal", item=number)["entries"][-1] == {
            "field": "assignee", "from": "ann", "to": None, "by": "bob"}


def test_remove_user_leaves_items_of_others(tracker):
    with_ann(tracker, "a")
    run(tracker, "add_user", user="bob")
    run(tracker, "assign", item=1, user="bob")
    run(tracker, "remove_user", user="ann")
    assert assignee_of(tracker, 1) == "bob"


def test_remove_user_leaves_archived_items_as_they_are(tracker):
    with_ann(tracker, "a")
    archive(tracker, 1)
    item = run(tracker, "show", item=1)
    journal = run(tracker, "journal", item=1)
    assert run(tracker, "remove_user", user="ann") == {"ok": True}
    assert run(tracker, "show", item=1) == item
    assert run(tracker, "journal", item=1) == journal


@pytest.mark.parametrize("name_reused", [False, True])
def test_unarchived_item_of_removed_user_is_assigned_to_nobody(tracker,
                                                              name_reused):
    with_ann(tracker, "a")
    archive(tracker, 1)
    run(tracker, "remove_user", user="ann")
    if name_reused:
        run(tracker, "add_user", user="ann")
    assert run(tracker, "unarchive", item=1) == {"ok": True}
    assert assignee_of(tracker, 1) is None


def test_new_assignee_survives_archiving_again(tracker):
    with_ann(tracker, "a")
    archive(tracker, 1)
    run(tracker, "remove_user", user="ann")
    run(tracker, "unarchive", item=1)
    run(tracker, "add_user", user="ann")
    run(tracker, "assign", item=1, user="ann")
    run(tracker, "archive", item=1)
    run(tracker, "unarchive", item=1)
    assert assignee_of(tracker, 1) == "ann"


def test_refused_bulk_unarchive_keeps_the_note_on_removed_user(tracker):
    with_ann(tracker, "a")
    archive(tracker, 1)
    run(tracker, "remove_user", user="ann")
    answer = run(tracker, "bulk", change={"do": "unarchive"}, items=[1, 9])
    assert answer == {"ok": False, "error": "unknown_item", "item": 9}
    assert assignee_of(tracker, 1) == "ann"
    run(tracker, "add_user", user="ann")
    run(tracker, "unarchive", item=1)
    assert assignee_of(tracker, 1) is None


def test_name_of_removed_user_is_unknown(tracker):
    with_ann(tracker)
    run(tracker, "remove_user", user="ann")
    assert run(tracker, "inbox", user="ann") == refused("unknown_user")
    assert run(tracker, "load", user="ann") == refused("unknown_user")
    assert run(tracker, "remove_user", user="ann") == refused("unknown_user")


def test_new_user_of_a_removed_name_has_nothing_of_the_old_one(tracker):
    with_ann(tracker, "watched", "archived")
    run(tracker, "set_limit", user="ann", limit=0)
    run(tracker, "set_role", user="ann", role="guest")
    run(tracker, "watch", item=1, user="ann")
    run(tracker, "watch", item=2, user="ann")
    run(tracker, "edit", item=1, title="b")
    archive(tracker, 2)
    run(tracker, "remove_user", user="ann")
    assert run(tracker, "add_user", user="ann") == {"ok": True}

    assert run(tracker, "inbox", user="ann") == {"ok": True, "notices": []}
    run(tracker, "edit", item=1, title="c")
    run(tracker, "unarchive", item=2)
    assert run(tracker, "inbox", user="ann") == {"ok": True, "notices": []}
    run(tracker, "assign", item=1, user="ann")
    assert run(tracker, "start", item=1) == {"ok": True}
    run(tracker, "protect", on=True, by="ann")
    assert run(tracker, "edit", item=1, title="d", by="ann") == {"ok": True}


@pytest.mark.parametrize("by", [None, "gus", "nobody"])
def test_protection_lets_only_members_remove_users(tracker, by):
    with_ann(tracker)
    run(tracker, "add_user", user="gus")
    run(tracker, "set_role", user="gus", role="guest")
    run(tracker, "protect", on=True)
    assert run(tracker, "remove_user", user="ann", by=by) == refused(
        "not_allowed")
    assert run(tracker, "inbox", user="ann")["ok"]


def test_bulk_cannot_remove_users(tracker):
    with_ann(tracker, "a")
    change = {"do": "remove_user", "user": "ann"}
    assert run(tracker, "bulk", change=change, items=[1]) == refused(
        "bad_value")
    assert assignee_of(tracker, 1) == "ann"


def rename_label(tracker, label="outside", name="garden", **fields):
    return run(tracker, "rename_label", label=label, name=name, **fields)


def labels_of(tracker, number):
    return run(tracker, "show", item=number)["labels"]


@pytest.fixture
def labelled(tracker):
    """Item 1 has outside and paint, item 2 garden and outside, item 3 paint."""
    for number, names in enumerate(
            [["outside", "paint"], ["garden", "outside"], ["paint"]], start=1):
        run(tracker, "create", title="a")
        for name in names:
            run(tracker, "add_label", item=number, label=name)
    return tracker


def test_rename_label_replaces_it_on_all_items_that_have_it(labelled):
    assert rename_label(labelled) == {"ok": True}
    assert labels_of(labelled, 1) == ["garden", "paint"]
    assert labels_of(labelled, 2) == ["garden"]
    assert labels_of(labelled, 3) == ["paint"]


def test_rename_label_cleans_both_labels(labelled):
    assert rename_label(labelled, " OutSide ", "\tYard\n") == {"ok": True}
    assert labels_of(labelled, 1) == ["paint", "yard"]


@pytest.mark.parametrize("label, name", [
    ("outside", " Outside"), ("door", "garden")])
def test_rename_label_that_changes_nothing(labelled, label, name):
    assert rename_label(labelled, label, name) == {"ok": True}
    assert labels_of(labelled, 1) == ["outside", "paint"]
    assert len(journal(labelled)) == 2


@pytest.mark.parametrize("label, name", [(" ", "garden"), ("outside", "")])
def test_rename_label_refuses_empty_labels(labelled, label, name):
    assert rename_label(labelled, label, name) == refused("bad_value")
    assert labels_of(labelled, 1) == ["outside", "paint"]


def test_rename_label_leaves_archived_items_as_they_are(labelled):
    archive(labelled, 1)
    entries = journal(labelled)
    assert rename_label(labelled) == {"ok": True}
    assert labels_of(labelled, 1) == ["outside", "paint"]
    assert labels_of(labelled, 2) == ["garden"]
    assert journal(labelled) == entries


def test_rename_label_is_journaled_and_noticed(labelled):
    run(labelled, "add_user", user="ann")
    run(labelled, "watch", item=1, user="ann")
    rename_label(labelled, by="bob")
    assert journal(labelled)[-1] == entry(
        "labels", ["outside", "paint"], ["garden", "paint"], by="bob")
    assert run(labelled, "inbox", user="ann")["notices"] == [
        {"item": 1, "field": "labels"}]


@pytest.mark.parametrize("role, answer", [
    ("member", {"ok": True}), ("guest", refused("not_allowed"))])
def test_rename_label_under_protection_is_for_members(labelled, role, answer):
    run(labelled, "add_user", user="ann")
    run(labelled, "set_role", user="ann", role=role)
    run(labelled, "protect", on=True)
    assert rename_label(labelled, by="ann") == answer


def test_bulk_does_not_give_rename_label(labelled):
    answer = run(labelled, "bulk", items=[1], change={
        "do": "rename_label", "label": "outside", "name": "garden"})
    assert answer == refused("bad_value")
