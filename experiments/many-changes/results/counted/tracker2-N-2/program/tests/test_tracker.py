import pytest

from journal import Journal
from tracker import Tracker, User


@pytest.fixture
def tracker():
    return Tracker()


def do(tracker, name, **fields):
    return tracker.handle({"do": name, **fields})


def refused(code):
    return {"ok": False, "error": code}


def test_create_numbers_items_from_one(tracker):
    assert do(tracker, "create", title="a") == {"ok": True, "item": 1}
    assert do(tracker, "create", title="b") == {"ok": True, "item": 2}


def test_show_answers_with_all_fields_and_trimmed_title(tracker):
    do(tracker, "create", title=" \t Paint the door \n")
    assert do(tracker, "show", item=1) == {
        "ok": True, "item": 1, "title": "Paint the door",
        "state": "open", "priority": 3, "labels": [], "assignee": None,
        "blocked_by": [], "parent": None, "archived": False,
        "estimate": 0, "sprint": None}


@pytest.mark.parametrize("title", ["", "  \t\n"])
def test_empty_title_is_refused_and_uses_no_number(tracker, title):
    assert do(tracker, "create", title=title) == refused("bad_value")
    assert do(tracker, "list") == {"ok": True, "items": []}
    assert do(tracker, "create", title="a") == {"ok": True, "item": 1}


def test_close_and_reopen(tracker):
    do(tracker, "create", title="a")
    assert do(tracker, "close", item=1) == {"ok": True}
    assert do(tracker, "show", item=1)["state"] == "done"
    assert do(tracker, "reopen", item=1) == {"ok": True}
    assert do(tracker, "show", item=1)["state"] == "open"


def test_wrong_state_changes_nothing(tracker):
    do(tracker, "create", title="a")
    assert do(tracker, "reopen", item=1) == refused("wrong_state")
    assert do(tracker, "show", item=1)["state"] == "open"
    do(tracker, "close", item=1)
    assert do(tracker, "close", item=1) == refused("wrong_state")
    assert do(tracker, "show", item=1)["state"] == "done"


@pytest.mark.parametrize("name", ["show", "start", "close", "reopen"])
@pytest.mark.parametrize("number", [0, -1, 2])
def test_unknown_item(tracker, name, number):
    do(tracker, "create", title="a")
    assert do(tracker, name, item=number) == refused("unknown_item")


def test_unknown_command(tracker):
    assert do(tracker, "delete", item=9) == refused("unknown_command")


def test_list_answers_with_all_items(tracker):
    do(tracker, "create", title="a")
    do(tracker, "create", title="b")
    do(tracker, "close", item=2)
    assert do(tracker, "list") == {"ok": True, "items": [
        {"item": 1, "title": "a", "state": "open", "priority": 3},
        {"item": 2, "title": "b", "state": "done", "priority": 3},
    ]}


def listed(tracker, **fields):
    return [row["item"] for row in do(tracker, "list", **fields)["items"]]


@pytest.fixture
def mixed(tracker):
    """Items 1 to 5: open, doing, done, open, doing."""
    for title in "abcde":
        do(tracker, "create", title=title)
    for name, number in [("start", 2), ("close", 3), ("start", 5)]:
        do(tracker, name, item=number)
    return tracker


def test_start_and_close_from_doing(tracker):
    do(tracker, "create", title="a")
    assert do(tracker, "start", item=1) == {"ok": True}
    assert do(tracker, "show", item=1)["state"] == "doing"
    assert do(tracker, "close", item=1) == {"ok": True}
    assert do(tracker, "show", item=1)["state"] == "done"


@pytest.mark.parametrize("before, name, state", [
    (["start"], "start", "doing"),
    (["close"], "start", "done"),
    (["start"], "reopen", "doing"),
])
def test_wrong_state_around_doing(tracker, before, name, state):
    do(tracker, "create", title="a")
    for earlier in before:
        do(tracker, earlier, item=1)
    assert do(tracker, name, item=1) == refused("wrong_state")
    assert do(tracker, "show", item=1)["state"] == state


@pytest.mark.parametrize("state, numbers", [
    ("open", [1, 4]), ("doing", [2, 5]), ("done", [3])])
def test_list_by_state(mixed, state, numbers):
    assert listed(mixed, state=state) == numbers


@pytest.mark.parametrize("state", ["", "closed", "Open", " open"])
def test_list_refuses_another_state(tracker, state):
    assert do(tracker, "list", state=state) == refused("bad_value")


@pytest.mark.parametrize("fields, numbers", [
    ({"first": 1}, [1]),
    ({"first": 3}, [1, 2, 3]),
    ({"first": 2.0}, [1, 2]),
    ({"first": 99}, [1, 2, 3, 4, 5]),
    ({"first": 1, "state": "doing"}, [2]),
])
def test_list_first(mixed, fields, numbers):
    assert listed(mixed, **fields) == numbers


@pytest.mark.parametrize("first", [0, -1, 1.5, float("inf"), float("nan")])
def test_list_refuses_bad_first(mixed, first):
    assert do(mixed, "list", first=first) == refused("bad_value")


def test_set_priority_answers_with_the_value_before(tracker):
    do(tracker, "create", title="a")
    assert do(tracker, "set_priority", item=1, priority=1) == {
        "ok": True, "before": 3}
    assert do(tracker, "set_priority", item=1, priority=5.0) == {
        "ok": True, "before": 1}
    priority = do(tracker, "show", item=1)["priority"]
    assert priority == 5 and isinstance(priority, int)


@pytest.mark.parametrize(
    "priority", [0, 6, -1, 2.5, float("inf"), float("nan")])
@pytest.mark.parametrize("number", [1, 9])
def test_set_priority_refuses_bad_value_first(tracker, priority, number):
    do(tracker, "create", title="a")
    answer = do(tracker, "set_priority", item=number, priority=priority)
    assert answer == refused("bad_value")
    assert do(tracker, "show", item=1)["priority"] == 3


def test_set_priority_of_unknown_item(tracker):
    assert do(tracker, "set_priority", item=1, priority=2) == refused(
        "unknown_item")


@pytest.mark.parametrize("fields, numbers", [
    ({}, [2, 5, 1, 3, 4]),
    ({"first": 3}, [2, 5, 1]),
    ({"state": "open"}, [1, 4]),
    ({"state": "doing", "first": 1}, [2]),
])
def test_list_is_sorted_by_priority_then_number(mixed, fields, numbers):
    for number, priority in [(5, 5), (4, 2), (2, 5)]:
        do(mixed, "set_priority", item=number, priority=priority)
    assert listed(mixed, **fields) == numbers


def entry(field, old, new, by=None):
    return {"field": field, "from": old, "to": new, "by": by}


def journal(tracker, number=1, **fields):
    answer = do(tracker, "journal", item=number, **fields)
    assert answer["ok"]
    return answer["entries"]


def test_creating_and_reading_write_nothing(tracker):
    do(tracker, "create", title="a")
    do(tracker, "show", item=1)
    do(tracker, "list")
    assert journal(tracker) == []
    assert journal(tracker) == []


def test_journal_begins_with_the_last_command(tracker):
    do(tracker, "create", title="a")
    do(tracker, "start", item=1)
    do(tracker, "set_priority", item=1, priority=1)
    do(tracker, "close", item=1)
    assert journal(tracker) == [
        entry("state", "doing", "done"),
        entry("priority", 3, 1),
        entry("state", "open", "doing"),
    ]
    assert journal(tracker, first=1) == [entry("state", "doing", "done")]


def test_each_item_has_its_own_journal(tracker):
    do(tracker, "create", title="a")
    do(tracker, "create", title="b")
    do(tracker, "start", item=2)
    assert journal(tracker, 1) == []
    assert journal(tracker, 2) == [entry("state", "open", "doing")]


@pytest.mark.parametrize("name, fields", [
    ("set_priority", {"priority": 3}),
    ("set_priority", {"priority": 9}),
    ("reopen", {}),
])
def test_no_entry_without_a_change(tracker, name, fields):
    do(tracker, "create", title="a")
    do(tracker, name, item=1, **fields)
    assert journal(tracker) == []


@pytest.mark.parametrize("fields, code", [
    ({"item": 1}, "unknown_item"),
    ({"item": 1, "first": 0}, "bad_value"),
])
def test_journal_refusals(tracker, fields, code):
    assert do(tracker, "journal", **fields) == refused(code)


def test_changes_of_one_command_stand_by_field_name():
    before = {"title": "a", "state": "open", "priority": 3}
    after = {"title": "b", "state": "done", "priority": 3}
    journal_of_one = Journal()
    journal_of_one.record({1: before}, {1: after}, None, {})
    assert journal_of_one.entries(1) == [
        entry("state", "open", "done"), entry("title", "a", "b")]


def test_edit_changes_the_title_and_journals_it(tracker):
    do(tracker, "create", title="a")
    assert do(tracker, "edit", item=1, title=" Paint both doors ") == {
        "ok": True}
    assert do(tracker, "show", item=1)["title"] == "Paint both doors"
    assert journal(tracker) == [entry("title", "a", "Paint both doors")]


@pytest.mark.parametrize("number", [1, 9])
def test_edit_refuses_empty_title_first(tracker, number):
    do(tracker, "create", title="a")
    assert do(tracker, "edit", item=number, title=" \t") == refused("bad_value")
    assert do(tracker, "show", item=1)["title"] == "a"
    assert journal(tracker) == []


def labels(tracker):
    return do(tracker, "show", item=1)["labels"]


def test_labels_are_cleaned_and_alphabetical(tracker):
    do(tracker, "create", title="a")
    for label in [" Outside\n", "door", "OUTSIDE"]:
        assert do(tracker, "add_label", item=1, label=label) == {"ok": True}
    assert labels(tracker) == ["door", "outside"]
    assert do(tracker, "remove_label", item=1, label=" Door ") == {"ok": True}
    assert labels(tracker) == ["outside"]


def test_journal_of_labels_has_only_real_changes(tracker):
    do(tracker, "create", title="a")
    do(tracker, "add_label", item=1, label="x")
    do(tracker, "add_label", item=1, label="X")
    assert do(tracker, "remove_label", item=1, label="y") == {"ok": True}
    do(tracker, "remove_label", item=1, label="x")
    assert journal(tracker) == [
        entry("labels", ["x"], []), entry("labels", [], ["x"])]


@pytest.mark.parametrize("name", ["add_label", "remove_label"])
@pytest.mark.parametrize("label", ["", " \t\n", "a" * 13])
@pytest.mark.parametrize("number", [1, 9])
def test_bad_label_is_refused_first(tracker, name, label, number):
    do(tracker, "create", title="a")
    assert do(tracker, name, item=number, label=label) == refused("bad_value")
    assert labels(tracker) == []


def test_label_of_twelve_characters_is_accepted(tracker):
    do(tracker, "create", title="a")
    do(tracker, "add_label", item=1, label="  " + "a" * 12 + "  ")
    assert labels(tracker) == ["a" * 12]


@pytest.mark.parametrize("name, fields", [
    ("edit", {"title": "b"}),
    ("add_label", {"label": "x"}),
    ("remove_label", {"label": "x"}),
])
def test_title_and_labels_of_unknown_item(tracker, name, fields):
    assert do(tracker, name, item=1, **fields) == refused("unknown_item")


def assignee(tracker):
    return do(tracker, "show", item=1)["assignee"]


@pytest.fixture
def staffed(tracker):
    """Item 1 and the user ann."""
    do(tracker, "create", title="a")
    do(tracker, "add_user", user="ann")
    return tracker


def test_assign_and_unassign_are_journalled(staffed):
    assert do(staffed, "assign", item=1, user="ann") == {"ok": True}
    assert assignee(staffed) == "ann"
    assert do(staffed, "assign", item=1, user="ann") == {"ok": True}
    assert do(staffed, "assign", item=1, user=None) == {"ok": True}
    assert assignee(staffed) is None
    assert journal(staffed) == [
        entry("assignee", "ann", None), entry("assignee", None, "ann")]


def test_user_name_is_trimmed_and_keeps_its_case(staffed):
    assert do(staffed, "add_user", user=" Ann\t") == {"ok": True}
    assert do(staffed, "assign", item=1, user="Ann") == {"ok": True}
    assert assignee(staffed) == "Ann"


@pytest.mark.parametrize("name", ["ann", "  ann\n"])
def test_name_in_use(staffed, name):
    assert do(staffed, "add_user", user=name) == refused("exists")


@pytest.mark.parametrize("name", ["", " \t\n", "a" * 13])
def test_bad_user_name(tracker, name):
    assert do(tracker, "add_user", user=name) == refused("bad_value")


def test_user_name_of_twelve_characters_is_accepted(tracker):
    assert do(tracker, "add_user", user=" " + "a" * 12 + " ") == {"ok": True}


@pytest.mark.parametrize("name", ["bob", "Ann", " ann", ""])
def test_unknown_user_changes_nothing(staffed, name):
    do(staffed, "assign", item=1, user="ann")
    assert do(staffed, "assign", item=1, user=name) == refused("unknown_user")
    assert assignee(staffed) == "ann"
    assert journal(staffed) == [entry("assignee", None, "ann")]


@pytest.mark.parametrize("user", ["ann", "bob", None])
def test_unknown_item_comes_before_unknown_user(staffed, user):
    assert do(staffed, "assign", item=9, user=user) == refused("unknown_item")


@pytest.fixture
def three(tracker):
    """Items 1 to 3, all open."""
    for title in "abc":
        do(tracker, "create", title=title)
    return tracker


def block(tracker, number, by):
    return do(tracker, "block", item=number, blocker=by)


def shown(tracker, number=1):
    return do(tracker, "show", item=number)


def test_block_and_unblock_are_journalled_once(three):
    for by in [3, 2.0, 3]:
        assert block(three, 1, by) == {"ok": True}
    assert shown(three)["blocked_by"] == [2, 3]
    for _ in range(2):
        assert do(three, "unblock", item=1, blocker=2) == {"ok": True}
    assert shown(three)["blocked_by"] == [3]
    assert journal(three) == [
        entry("blocked_by", [2, 3], [3]),
        entry("blocked_by", [3], [2, 3]),
        entry("blocked_by", [], [3])]


@pytest.mark.parametrize("name", ["block", "unblock"])
@pytest.mark.parametrize("number, by", [(9, 1), (1, 9), (9, 9)])
def test_block_of_unknown_item(three, name, number, by):
    assert do(three, name, item=number, blocker=by) == refused("unknown_item")


def test_done_item_gets_no_new_blocker(three):
    block(three, 1, 2)
    do(three, "close", item=2)
    do(three, "close", item=1)
    assert block(three, 1, 3) == refused("wrong_state")
    assert block(three, 1, 1) == refused("wrong_state")
    assert block(three, 1, 2) == {"ok": True}
    assert do(three, "unblock", item=1, blocker=2) == {"ok": True}
    assert shown(three)["blocked_by"] == []


@pytest.mark.parametrize("number, by", [(1, 1), (2, 1), (3, 1)])
def test_cycle_changes_nothing(three, number, by):
    block(three, 1, 2)
    block(three, 2, 3)
    before = shown(three, number), journal(three, number)
    assert block(three, number, by) == refused("cycle")
    assert (shown(three, number), journal(three, number)) == before


def test_cycle_over_done_items_is_refused(three):
    block(three, 1, 2)
    do(three, "close", item=2)
    do(three, "close", item=1)
    do(three, "reopen", item=2)
    assert block(three, 2, 1) == refused("cycle")


def test_waiting_item_can_be_started(three):
    block(three, 1, 2)
    assert do(three, "start", item=1) == {"ok": True}
    assert shown(three)["state"] == "doing"


@pytest.mark.parametrize("before", [[], ["start"]])
def test_waiting_item_cannot_be_closed(three, before):
    block(three, 1, 2)
    for earlier in before:
        do(three, earlier, item=1)
    fields, entries = shown(three), journal(three)
    assert do(three, "close", item=1) == refused("blocked")
    assert shown(three) == fields
    assert journal(three) == entries
    do(three, "close", item=2)
    assert do(three, "close", item=1) == {"ok": True}


def test_blocker_of_a_doing_item_holds_it_until_unblocked(three):
    do(three, "start", item=1)
    assert block(three, 1, 2) == {"ok": True}
    assert shown(three)["state"] == "doing"
    assert do(three, "start", item=1) == refused("wrong_state")
    assert do(three, "close", item=1) == refused("blocked")
    do(three, "unblock", item=1, blocker=2)
    assert do(three, "close", item=1) == {"ok": True}


def test_reopened_blocker_holds_the_item_again(three):
    block(three, 1, 2)
    do(three, "close", item=2)
    do(three, "close", item=1)
    do(three, "reopen", item=2)
    assert shown(three)["state"] == "done"
    assert do(three, "reopen", item=1) == {"ok": True}
    assert do(three, "start", item=1) == {"ok": True}
    assert do(three, "close", item=1) == refused("blocked")


def test_a_later_command_is_held_too(three):
    """A command that checks nothing itself is undone as a whole."""
    def close_all(command):
        for number in (3, 1):
            three._items[number].state = "done"
        three._users["ann"] = User()
        return {}

    three._commands["close_all"] = close_all
    block(three, 1, 2)
    assert do(three, "close_all") == refused("blocked")
    assert shown(three, 3)["state"] == "open"
    assert journal(three, 3) == []
    assert do(three, "add_user", user="ann") == {"ok": True}


def set_parent(tracker, number, parent):
    return do(tracker, "set_parent", item=number, parent=parent)


def states(tracker):
    return [row["state"] for row in sorted(
        do(tracker, "list")["items"], key=lambda row: row["item"])]


@pytest.fixture
def nested(three):
    """Item 3 is a part of item 2, which is a part of item 1; all done."""
    set_parent(three, 2, 1)
    set_parent(three, 3, 2)
    for number in (3, 2, 1):
        do(three, "close", item=number)
    return three


def test_set_parent_answers_before_and_is_journalled(three):
    assert set_parent(three, 2, 1.0) == {"ok": True, "before": None}
    assert set_parent(three, 2, 3) == {"ok": True, "before": 1}
    assert set_parent(three, 2, None) == {"ok": True, "before": 3}
    assert shown(three, 2)["parent"] is None
    assert journal(three, 2) == [
        entry("parent", 3, None), entry("parent", 1, 3),
        entry("parent", None, 1)]


def test_create_with_parent(three):
    assert do(three, "create", title="d", parent=2) == {"ok": True, "item": 4}
    assert shown(three, 4)["parent"] == 2
    assert journal(three, 4) == []
    do(three, "create", title="e", parent=None)
    assert shown(three, 5)["parent"] is None


@pytest.mark.parametrize("title, code", [
    ("d", "unknown_item"), (" ", "bad_value")])
@pytest.mark.parametrize("parent", [4, 9])
def test_create_with_unknown_parent_creates_nothing(three, title, code, parent):
    answer = do(three, "create", title=title, parent=parent)
    assert answer == refused(code)
    assert len(states(three)) == 3


@pytest.mark.parametrize("number, parent", [(9, 1), (1, 9), (9, None)])
def test_set_parent_of_unknown_item(three, number, parent):
    assert set_parent(three, number, parent) == refused("unknown_item")


@pytest.mark.parametrize("number, parent", [(1, 1), (1, 2), (1, 3)])
def test_part_of_itself_changes_nothing(nested, number, parent):
    before = states(nested), journal(nested)
    assert set_parent(nested, number, parent) == refused("cycle")
    assert (states(nested), journal(nested)) == before
    assert shown(nested, number)["parent"] is None


def test_item_with_open_part_cannot_be_closed(three):
    set_parent(three, 2, 1)
    do(three, "start", item=2)
    assert do(three, "close", item=1) == refused("open_parts")
    assert states(three) == ["open", "doing", "open"]
    do(three, "close", item=2)
    assert do(three, "close", item=1) == {"ok": True}
    assert do(three, "close", item=1) == refused("wrong_state")


def test_blocked_comes_before_open_parts(three):
    set_parent(three, 2, 1)
    block(three, 1, 3)
    assert do(three, "close", item=1) == refused("blocked")


def test_reopened_part_opens_all_above(nested):
    assert do(nested, "reopen", item=3) == {"ok": True}
    assert states(nested) == ["open", "open", "open"]
    assert journal(nested)[0] == entry("state", "done", "open")


@pytest.mark.parametrize("name, fields", [
    ("create", {"title": "d", "parent": 3}),
    ("set_parent", {"item": 4, "parent": 3}),
])
def test_new_open_part_opens_all_above(nested, name, fields):
    if name == "set_parent":
        do(nested, "create", title="d")
    assert do(nested, name, **fields)["ok"]
    assert states(nested) == ["open", "open", "open", "open"]


def test_new_done_part_opens_nothing(nested):
    do(nested, "create", title="d")
    do(nested, "close", item=4)
    set_parent(nested, 4, 3)
    assert states(nested) == ["done"] * 4


def add_command(tracker, **new_states):
    """A later command that only sets states, such as item_1="done"."""
    def run(command):
        for name, state in new_states.items():
            tracker._items[int(name.removeprefix("item_"))].state = state
        return {}

    tracker._commands["later"] = run


def test_later_command_opens_all_above(nested):
    add_command(nested, item_3="doing")
    assert do(nested, "later") == {"ok": True}
    assert states(nested) == ["open", "open", "doing"]


def test_later_command_cannot_close_over_open_parts(three):
    set_parent(three, 2, 1)
    add_command(three, item_1="done", item_3="doing")
    assert do(three, "later") == refused("open_parts")
    assert states(three) == ["open"] * 3


def test_later_command_may_close_item_with_its_parts(three):
    set_parent(three, 2, 1)
    add_command(three, item_1="done", item_2="done")
    assert do(three, "later") == {"ok": True}
    assert states(three) == ["done", "done", "open"]


def test_opening_again_counts_for_blocking(nested):
    """Item 4 waits for item 1, which the same command opens again."""
    do(nested, "create", title="d")
    block(nested, 4, 1)
    add_command(nested, item_3="open", item_4="done")
    assert do(nested, "later") == refused("blocked")
    assert states(nested) == ["done", "done", "done", "open"]


@pytest.fixture
def searchable(tracker):
    """Three items; 1 and 2 are labelled, 1 and 3 belong to someone."""
    for title in ["Paint the DOOR", "Oil the doors", "Mow the lawn"]:
        do(tracker, "create", title=title)
    for user in ["ann", "Ann"]:
        do(tracker, "add_user", user=user)
    for number in (1, 2):
        do(tracker, "add_label", item=number, label="outside")
    do(tracker, "assign", item=1, user="ann")
    do(tracker, "assign", item=3, user="Ann")
    do(tracker, "close", item=2)
    return tracker


def found(tracker, **fields):
    return [row["item"] for row in do(tracker, "search", **fields)["items"]]


@pytest.mark.parametrize("fields, numbers", [
    ({}, [1, 2, 3]),
    ({"text": "door"}, [1, 2]),
    ({"text": "T ThE DoOr"}, [1]),
    ({"text": ""}, [1, 2, 3]),
    ({"text": "window"}, []),
    ({"label": " OutSide "}, [1, 2]),
    ({"label": "inside"}, []),
    ({"state": "open"}, [1, 3]),
    ({"assignee": "ann"}, [1]),
    ({"assignee": "Ann"}, [3]),
    ({"assignee": None}, [2]),
    ({"text": "door", "label": "outside", "state": "open",
      "assignee": "ann"}, [1]),
    ({"text": "lawn", "label": "outside"}, []),
    ({"first": 2}, [1, 2]),
    ({"text": "the", "state": "open", "first": 1}, [1]),
])
def test_search(searchable, fields, numbers):
    assert found(searchable, **fields) == numbers


def test_search_answers_with_rows_sorted_by_priority(searchable):
    do(searchable, "set_priority", item=2, priority=5)
    assert do(searchable, "search", text="door") == {"ok": True, "items": [
        {"item": 2, "title": "Oil the doors", "state": "done", "priority": 5},
        {"item": 1, "title": "Paint the DOOR", "state": "open", "priority": 3},
    ]}


@pytest.mark.parametrize("fields, code", [
    ({"assignee": "bob"}, "unknown_user"),
    ({"assignee": " ann"}, "unknown_user"),
    ({"state": "closed"}, "bad_value"),
    ({"label": " "}, "bad_value"),
    ({"label": "a" * 13}, "bad_value"),
    ({"first": 0}, "bad_value"),
    ({"assignee": "bob", "state": "closed"}, "bad_value"),
    ({"assignee": "bob", "label": ""}, "bad_value"),
    ({"assignee": "bob", "first": 0}, "bad_value"),
])
def test_search_refusals(searchable, fields, code):
    assert do(searchable, "search", **fields) == refused(code)


@pytest.fixture
def archived(three):
    """Items 1 to 3; item 1 is done and archived, 2 and 3 are open."""
    do(three, "close", item=1)
    do(three, "archive", item=1)
    return three


def test_archive_and_unarchive_are_shown_and_journalled(archived):
    assert shown(archived)["archived"] is True
    assert do(archived, "unarchive", item=1) == {"ok": True}
    assert shown(archived)["archived"] is False
    assert listed(archived) == [1, 2, 3]
    assert journal(archived)[:2] == [
        entry("archived", True, False), entry("archived", False, True)]


@pytest.mark.parametrize("name", ["archive", "unarchive"])
def test_archive_refusals_of_an_open_item(three, name):
    assert do(three, name, item=1) == refused("wrong_state")
    assert do(three, name, item=9) == refused("unknown_item")


def test_archived_item_is_in_no_list(archived):
    assert listed(archived) == [2, 3]
    assert listed(archived, state="done") == []
    assert listed(archived, first=1) == [2]
    assert found(archived, text="a") == []


@pytest.mark.parametrize("name, fields", [
    ("archive", {"item": 1}),
    ("start", {"item": 1}),
    ("close", {"item": 1}),
    ("reopen", {"item": 1}),
    ("set_priority", {"item": 1, "priority": 3}),
    ("edit", {"item": 1, "title": "a"}),
    ("add_label", {"item": 1, "label": "x"}),
    ("remove_label", {"item": 1, "label": "x"}),
    ("assign", {"item": 1, "user": None}),
    ("block", {"item": 1, "blocker": 2}),
    ("block", {"item": 2, "blocker": 1}),
    ("unblock", {"item": 1, "blocker": 2}),
    ("unblock", {"item": 2, "blocker": 1}),
    ("set_parent", {"item": 1, "parent": None}),
    ("set_parent", {"item": 2, "parent": 1}),
    ("set_parent", {"item": 1, "parent": 1}),
    ("create", {"title": "d", "parent": 1}),
])
def test_command_naming_an_archived_item(archived, name, fields):
    before = shown(archived), shown(archived, 2), journal(archived)
    assert do(archived, name, **fields) == refused("archived")
    assert (shown(archived), shown(archived, 2), journal(archived)) == before
    assert listed(archived) == [2, 3]


@pytest.mark.parametrize("name, fields, code", [
    ("set_priority", {"item": 1, "priority": 9}, "bad_value"),
    ("block", {"item": 1, "blocker": 9}, "unknown_item"),
    ("assign", {"item": 1, "user": "bob"}, "unknown_user"),
])
def test_errors_before_archived(archived, name, fields, code):
    assert do(archived, name, **fields) == refused(code)


def test_archived_blocker_counts_as_done(three):
    block(three, 2, 1)
    do(three, "close", item=1)
    do(three, "archive", item=1)
    assert shown(three, 2)["blocked_by"] == [1]
    assert do(three, "close", item=2) == {"ok": True}


@pytest.mark.parametrize("name, fields", [
    ("reopen", {"item": 3}),
    ("create", {"title": "d", "parent": 2}),
])
def test_archived_item_is_not_opened_by_its_parts(nested, name, fields):
    do(nested, "archive", item=1)
    assert do(nested, name, **fields) == refused("archived")
    assert states_shown(nested) == ["done"] * 3
    assert journal(nested, 3)[0] == entry("state", "open", "done")


def states_shown(tracker):
    return [shown(tracker, number)["state"] for number in (1, 2, 3)]


def test_part_of_an_archived_item_can_leave_it(nested):
    do(nested, "archive", item=1)
    assert set_parent(nested, 2, None) == {"ok": True, "before": 1}
    assert do(nested, "reopen", item=2) == {"ok": True}


@pytest.mark.parametrize("change", [True, False])
def test_a_later_command_is_refused_too(archived, change):
    """It changes an archived item unnamed, or names it and changes nothing."""
    def later(command):
        if change:
            archived._items[1].priority = 1
        else:
            archived._find(1)
        return {}

    archived._commands["later"] = later
    assert do(archived, "later") == refused("archived")
    assert shown(archived)["priority"] == 3


def estimate(tracker, number, hours):
    return do(tracker, "set_estimate", item=number, hours=hours)


def load(tracker, user="ann"):
    answer = do(tracker, "load", user=user)
    assert answer.pop("ok")
    return answer


@pytest.fixture
def estimated(three):
    """Items 1 and 2 are for ann, item 3 for bob; 1, 2 and 4 hours."""
    for user in ["ann", "bob"]:
        do(three, "add_user", user=user)
    for number, user, hours in [(1, "ann", 1), (2, "ann", 2), (3, "bob", 4)]:
        do(three, "assign", item=number, user=user)
        estimate(three, number, hours)
    return three


def test_set_estimate_answers_before_and_is_journalled(three):
    assert estimate(three, 1, 5.0) == {"ok": True, "before": 0}
    assert estimate(three, 1, 0) == {"ok": True, "before": 5}
    hours = shown(three)["estimate"]
    assert hours == 0 and isinstance(hours, int)
    assert do(three, "journal", item=1)["entries"] == [
        entry("estimate", 5, 0), entry("estimate", 0, 5)]


@pytest.mark.parametrize("hours", [-1, 1.5, float("inf"), float("nan")])
@pytest.mark.parametrize("number", [1, 9])
def test_bad_hours_change_nothing(three, number, hours):
    assert estimate(three, number, hours) == refused("bad_value")
    assert shown(three)["estimate"] == 0


def test_set_estimate_of_unknown_or_archived_item(three):
    assert estimate(three, 9, 1) == refused("unknown_item")
    do(three, "close", item=1)
    do(three, "archive", item=1)
    assert estimate(three, 1, 1) == refused("archived")
    assert shown(three)["estimate"] == 0


def test_load_sums_the_items_of_one_user(estimated):
    assert load(estimated) == {"hours": 3, "count": 2, "share": 42}
    assert load(estimated, "bob") == {"hours": 4, "count": 1, "share": 57}


def test_load_counts_items_without_hours_and_skips_unassigned(estimated):
    estimate(estimated, 2, 0)
    do(estimated, "assign", item=3, user=None)
    assert load(estimated) == {"hours": 1, "count": 2, "share": 20}
    assert load(estimated, "bob") == {"hours": 0, "count": 0, "share": 0}


def test_hours_of_done_items_count_nowhere(estimated):
    do(estimated, "close", item=2)
    assert load(estimated) == {"hours": 1, "count": 1, "share": 20}
    do(estimated, "archive", item=2)
    assert load(estimated) == {"hours": 1, "count": 1, "share": 20}
    do(estimated, "close", item=3)
    assert load(estimated) == {"hours": 1, "count": 1, "share": 100}


def test_share_is_100_when_there_are_no_hours(staffed):
    assert load(staffed) == {"hours": 0, "count": 0, "share": 100}


@pytest.mark.parametrize("user", ["eve", "Ann", " ann"])
def test_load_of_unknown_user(estimated, user):
    assert do(estimated, "load", user=user) == refused("unknown_user")


def set_role(tracker, user, role, **fields):
    return do(tracker, "set_role", user=user, role=role, **fields)


@pytest.fixture
def protected(three):
    """Items 1 to 3; ann is a member, gus a guest, and protection is on."""
    for user in ["ann", "gus"]:
        do(three, "add_user", user=user)
    set_role(three, "gus", "guest")
    assert do(three, "protect", on=True) == {"ok": True}
    return three


def test_set_role_answers_with_the_role_before(staffed):
    answer = set_role(staffed, "ann", "guest")
    assert answer == {"ok": True, "before": "member"}
    answer = set_role(staffed, "ann", "member")
    assert answer == {"ok": True, "before": "guest"}


@pytest.mark.parametrize("user, role, code", [
    ("ann", "admin", "bad_value"),
    ("ann", "Guest", "bad_value"),
    ("eve", "admin", "bad_value"),
    ("eve", "guest", "unknown_user"),
])
def test_set_role_refusals(staffed, user, role, code):
    assert set_role(staffed, user, role) == refused(code)


@pytest.mark.parametrize("by", [{}, {"by": None}, {"by": "gus"},
                                {"by": "eve"}, {"by": "Ann"}])
@pytest.mark.parametrize("name, fields", [
    ("start", {"item": 1}),
    ("close", {"item": 9}),
    ("set_priority", {"item": 1, "priority": 9}),
    ("add_user", {"user": "bob"}),
    ("set_role", {"user": "gus", "role": "member"}),
    ("protect", {"on": False}),
])
def test_only_members_may_change(protected, name, fields, by):
    assert do(protected, name, **fields, **by) == refused("not_allowed")
    assert shown(protected)["state"] == "open"
    assert do(protected, "start", item=1) == refused("not_allowed")


def test_member_may_change_and_switch_protection_off(protected):
    assert do(protected, "start", item=1, by="ann") == {"ok": True}
    assert do(protected, "protect", on=False, by="ann") == {"ok": True}
    assert do(protected, "close", item=1, by="eve") == {"ok": True}


@pytest.mark.parametrize("by", ["ann", "gus"])
def test_members_and_guests_may_create(protected, by):
    assert do(protected, "create", title="d", by=by) == {"ok": True, "item": 4}


@pytest.mark.parametrize("by", [{}, {"by": "eve"}])
def test_create_needs_a_user(protected, by):
    assert do(protected, "create", title="d", **by) == refused("not_allowed")
    assert listed(protected) == [1, 2, 3]


@pytest.mark.parametrize("name, fields", [
    ("show", {"item": 1}),
    ("list", {}),
    ("search", {}),
    ("journal", {"item": 1}),
    ("load", {"user": "ann"}),
])
def test_reading_is_not_protected(protected, name, fields):
    assert do(protected, name, **fields)["ok"]


def test_unknown_command_comes_before_not_allowed(protected):
    assert do(protected, "delete") == refused("unknown_command")


def test_later_command_is_protected(protected):
    add_command(protected, item_1="doing")
    assert do(protected, "later", by="gus") == refused("not_allowed")
    assert do(protected, "later", by="ann") == {"ok": True}


def test_journal_names_who_caused_each_change(protected):
    do(protected, "close", item=1, by="ann")
    do(protected, "create", title="part", parent=1, by="gus")
    assert journal(protected) == [
        entry("state", "done", "open", "gus"),
        entry("state", "open", "done", "ann")]


def set_limit(tracker, limit, user="ann"):
    return do(tracker, "set_limit", user=user, limit=limit)


@pytest.fixture
def busy(three):
    """Items 1 and 2 are for ann, who is doing item 1 and may do one."""
    do(three, "add_user", user="ann")
    for number in (1, 2):
        do(three, "assign", item=number, user="ann")
    do(three, "start", item=1)
    set_limit(three, 1)
    return three


def test_set_limit_answers_with_the_limit_before(staffed):
    assert set_limit(staffed, 2.0) == {"ok": True, "before": None}
    answer = set_limit(staffed, None)
    assert answer == {"ok": True, "before": 2}
    assert isinstance(answer["before"], int)
    assert set_limit(staffed, 0) == {"ok": True, "before": None}


@pytest.mark.parametrize("limit, user, code", [
    (-1, "ann", "bad_value"),
    (1.5, "ann", "bad_value"),
    (float("inf"), "ann", "bad_value"),
    (float("nan"), "ann", "bad_value"),
    (-1, "eve", "bad_value"),
    (1, "eve", "unknown_user"),
    (1, "Ann", "unknown_user"),
    (1, None, "unknown_user"),
])
def test_set_limit_refusals(staffed, limit, user, code):
    assert set_limit(staffed, limit, user) == refused(code)


def test_start_above_the_limit_changes_nothing(busy):
    assert do(busy, "start", item=2) == refused("too_much_work")
    assert shown(busy, 2)["state"] == "open"
    assert journal(busy, 2) == [entry("assignee", None, "ann")]


@pytest.mark.parametrize("limit", [2, None])
def test_start_within_the_limit(busy, limit):
    set_limit(busy, limit)
    assert do(busy, "start", item=2) == {"ok": True}


def test_limit_counts_only_the_items_of_that_user(busy):
    assert do(busy, "start", item=3) == {"ok": True}


def test_assigning_a_doing_item_can_be_too_much(busy):
    do(busy, "start", item=3)
    answer = do(busy, "assign", item=3, user="ann")
    assert answer == refused("too_much_work")
    assert shown(busy, 3)["assignee"] is None
    assert do(busy, "assign", item=2, user="ann") == {"ok": True}


def test_lower_limit_leaves_the_items_and_allows_less_work(busy):
    assert set_limit(busy, 0)["ok"]
    assert shown(busy)["state"] == "doing"
    assert do(busy, "assign", item=1, user="ann") == {"ok": True}
    assert do(busy, "start", item=2) == refused("too_much_work")
    assert do(busy, "close", item=1) == {"ok": True}


@pytest.mark.parametrize("changes, answer", [
    ({"item_2": "doing"}, refused("too_much_work")),
    ({"item_1": "open", "item_2": "doing"}, {"ok": True}),
])
def test_later_command_is_limited_by_the_number(busy, changes, answer):
    add_command(busy, **changes)
    assert do(busy, "later") == answer


@pytest.mark.parametrize("prepare, code", [
    (lambda tracker: do(tracker, "close", item=2), "wrong_state"),
])
def test_errors_before_too_much_work(busy, prepare, code):
    prepare(busy)
    assert do(busy, "start", item=2) == refused(code)


def test_starting_a_waiting_item_is_limited(busy):
    block(busy, 2, 3)
    assert do(busy, "start", item=2) == refused("too_much_work")


def test_blocked_comes_before_too_much_work(busy):
    block(busy, 3, 2)
    add_command(busy, item_2="doing", item_3="done")
    assert do(busy, "later") == refused("blocked")


def test_open_parts_comes_before_too_much_work(busy):
    set_parent(busy, 3, 2)
    add_command(busy, item_2="done", item_3="doing")
    do(busy, "assign", item=3, user="ann")
    assert do(busy, "later") == refused("open_parts")


def test_set_limit_is_protected(protected):
    assert set_limit(protected, 1) == refused("not_allowed")
    answer = do(protected, "set_limit", user="ann", limit=1, by="ann")
    assert answer == {"ok": True, "before": None}


def merge(tracker, number, into, **fields):
    return do(tracker, "merge", item=number, into=into, **fields)


@pytest.fixture
def five(three):
    """Items 1 to 5, all open."""
    for title in "de":
        do(three, "create", title=title)
    return three


def everything(tracker):
    return [(shown(tracker, number), journal(tracker, number))
            for number in range(1, 6)]


def test_merge_moves_labels_parts_and_waiting(five):
    for number, label in [(1, "red"), (1, "blue"), (2, "red"), (2, "tall")]:
        do(five, "add_label", item=number, label=label)
    set_parent(five, 3, 1)
    do(five, "start", item=4)
    block(five, 4, 1)
    block(five, 4, 5)
    block(five, 1, 5)
    assert merge(five, 1, 2.0) == {"ok": True}
    assert shown(five, 2)["labels"] == ["blue", "red", "tall"]
    assert shown(five, 1)["labels"] == ["blue", "red"]
    assert shown(five, 1)["state"] == "done"
    assert shown(five, 1)["blocked_by"] == []
    assert shown(five, 3)["parent"] == 2
    assert shown(five, 4)["blocked_by"] == [2, 5]
    assert shown(five, 4)["state"] == "doing"
    assert journal(five, 1)[:2] == [
        entry("blocked_by", [5], []), entry("state", "open", "done")]
    assert journal(five, 3)[0] == entry("parent", 1, 2)
    assert journal(five, 4)[0] == entry("blocked_by", [1, 5], [2, 5])


def test_merge_of_waiting_item_and_into_a_blocker_already_there(five):
    block(five, 1, 2)
    block(five, 3, 1)
    block(five, 3, 2)
    do(five, "start", item=1)
    assert merge(five, 1, 2) == {"ok": True}
    assert shown(five, 1)["state"] == "done"
    assert shown(five, 3)["blocked_by"] == [2]


def test_merge_keeps_the_parent_of_the_merged_item(five):
    set_parent(five, 1, 3)
    assert merge(five, 1, 2) == {"ok": True}
    assert shown(five, 1)["parent"] == 3
    assert shown(five, 2)["parent"] is None


def test_merge_moves_the_waiting_of_a_done_item(five):
    block(five, 3, 1)
    do(five, "close", item=1)
    do(five, "close", item=3)
    do(five, "reopen", item=1)
    assert merge(five, 1, 2) == {"ok": True}
    assert shown(five, 3)["blocked_by"] == [2]
    assert shown(five, 3)["state"] == "done"


@pytest.mark.parametrize("number, into, code", [
    (1, 1, "bad_value"), (9, 9, "bad_value"), (9, 1, "unknown_item"),
    (1, 9, "unknown_item"), (3, 1, "wrong_state"), (1, 3, "wrong_state")])
def test_merge_refusals(five, number, into, code):
    do(five, "close", item=3)
    before = everything(five)
    assert merge(five, number, into) == refused(code)
    assert everything(five) == before


@pytest.mark.parametrize("name, links", [
    ("block", [(2, 1)]),
    ("block", [(2, 3), (3, 1)]),
    ("set_parent", [(2, 1)]),
    ("set_parent", [(2, 3), (3, 1)]),
])
def test_merge_refuses_a_cycle(five, name, links):
    other = {"block": "blocker", "set_parent": "parent"}[name]
    for number, target in links:
        do(five, name, item=number, **{other: target})
    do(five, "add_label", item=1, label="red")
    before = everything(five)
    assert merge(five, 1, 2) == refused("cycle")
    assert everything(five) == before


@pytest.mark.parametrize("close_merged", [False, True])
@pytest.mark.parametrize("link", [
    lambda tracker: set_parent(tracker, 3, 1),
    lambda tracker: block(tracker, 3, 1),
])
def test_merge_cannot_change_an_archived_item(five, link, close_merged):
    link(five)
    do(five, "close", item=1)
    do(five, "close", item=3)
    do(five, "archive", item=3)
    if not close_merged:
        do(five, "reopen", item=1)
    before = everything(five)
    assert merge(five, 1, 2) == refused("archived")
    assert everything(five) == before


@pytest.mark.parametrize("number, into", [(1, 2), (2, 1)])
def test_merge_naming_an_archived_item(five, number, into):
    do(five, "close", item=1)
    do(five, "archive", item=1)
    assert merge(five, number, into) == refused("archived")


def test_merge_is_for_members(protected):
    assert merge(protected, 1, 2, by="gus") == refused("not_allowed")
    assert merge(protected, 1, 2, by="ann") == {"ok": True}


def bulk(tracker, items, change, **fields):
    return do(tracker, "bulk", items=items,
              change={"do": change.pop("name"), **change}, **fields)


def test_bulk_changes_each_named_item(five):
    assert bulk(five, [3, 1], {"name": "set_priority", "priority": 1}) == {
        "ok": True}
    assert [shown(five, n)["priority"] for n in (1, 2, 3)] == [1, 3, 1]


def test_bulk_follows_the_order_of_items(five):
    set_parent(five, 2, 1)
    before = everything(five)
    assert bulk(five, [1, 2], {"name": "close"}) == {
        "ok": False, "error": "open_parts", "item": 1}
    assert everything(five) == before
    assert bulk(five, [2, 1], {"name": "close"}) == {"ok": True}


@pytest.mark.parametrize("items, change, code, number", [
    ([1, 9], {"name": "close"}, "unknown_item", 9),
    ([1, 1], {"name": "close"}, "wrong_state", 1),
    ([2, 1], {"name": "set_priority", "priority": 9}, "bad_value", 2),
    ([2, 1], {"name": "assign", "user": "zed"}, "unknown_user", 2),
    ([1, 2], {"name": "block", "blocker": 2}, "cycle", 2),
])
def test_bulk_refused_for_one_item_changes_nothing(
        five, items, change, code, number):
    before = everything(five)
    assert bulk(five, items, change) == {
        "ok": False, "error": code, "item": number}
    assert everything(five) == before


@pytest.mark.parametrize("name", [
    "show", "journal", "list", "search", "load", "create", "add_user",
    "set_role", "set_limit", "protect", "bulk", "dance"])
def test_bulk_refuses_other_changes(five, name):
    assert bulk(five, [1], {"name": name}) == refused("bad_value")


def test_bulk_writes_one_journal_entry_for_the_whole_command(five):
    assert bulk(five, [1, 1], {"name": "add_label", "label": "a"}) == {
        "ok": True}
    assert len(do(five, "journal", item=1)["entries"]) == 1


def test_refused_bulk_writes_no_journal(five):
    bulk(five, [1, 9], {"name": "close"})
    assert do(five, "journal", item=1)["entries"] == []


def test_bulk_can_unarchive(five):
    bulk(five, [1, 2], {"name": "close"})
    assert bulk(five, [1, 2], {"name": "archive"}) == {"ok": True}
    assert bulk(five, [2, 1], {"name": "unarchive"}) == {"ok": True}


def test_bulk_takes_by_from_itself_only(protected):
    change = {"name": "close", "by": "ann"}
    assert bulk(protected, [1], dict(change)) == refused("not_allowed")
    assert bulk(protected, [1], dict(change), by="gus") == refused(
        "not_allowed")
    assert bulk(protected, [1], {"name": "close", "by": "gus"}, by="ann") == {
        "ok": True}
    assert do(protected, "journal", item=1)["entries"][0]["by"] == "ann"


def add_sprint(tracker, name="may", capacity=10, **fields):
    return do(tracker, "add_sprint", sprint=name, capacity=capacity, **fields)


def plan(tracker, number, name="may", **fields):
    return do(tracker, "plan", item=number, sprint=name, **fields)


def sprint(tracker, name="may", **fields):
    answer = do(tracker, "sprint", sprint=name, **fields)
    assert answer.pop("ok")
    answer["items"] = [row["item"] for row in answer["items"]]
    return answer


@pytest.fixture
def sprinted(three):
    """Items 1 to 3 with 4, 6 and 1 hours; 1 and 2 fill the sprint `may`."""
    add_sprint(three)
    for number, hours in [(1, 4), (2, 6), (3, 1)]:
        estimate(three, number, hours)
    plan(three, 1)
    plan(three, 2)
    return three


def test_plan_sets_the_sprint_and_is_journalled(sprinted):
    assert shown(sprinted)["sprint"] == "may"
    assert plan(sprinted, 1, None) == {"ok": True}
    assert shown(sprinted)["sprint"] is None
    assert journal(sprinted, 1)[0] == entry("sprint", "may", None)


def test_sprint_answers_with_rows_hours_and_progress(sprinted):
    do(sprinted, "set_priority", item=2, priority=5)
    assert do(sprinted, "sprint", sprint="may") == {
        "ok": True, "hours": 10, "progress": 0, "items": [
            {"item": 2, "title": "b", "state": "open", "priority": 5},
            {"item": 1, "title": "a", "state": "open", "priority": 3}]}
    do(sprinted, "close", item=1)
    assert sprint(sprinted, first=1) == {
        "items": [2], "hours": 6, "progress": 50}


def test_archived_item_is_left_out_of_the_sprint(sprinted):
    do(sprinted, "close", item=1)
    do(sprinted, "archive", item=1)
    assert sprint(sprinted) == {"items": [2], "hours": 6, "progress": 0}


def test_empty_sprint(tracker):
    add_sprint(tracker, capacity=0)
    assert sprint(tracker) == {"items": [], "hours": 0, "progress": 100}


@pytest.mark.parametrize("name, capacity, code", [
    (" ", 1, "bad_value"),
    ("a" * 13, 1, "bad_value"),
    ("june", -1, "bad_value"),
    ("june", 1.5, "bad_value"),
    ("may", -1, "bad_value"),
    (" may ", 1, "exists"),
])
def test_add_sprint_refusals(sprinted, name, capacity, code):
    assert add_sprint(sprinted, name, capacity) == refused(code)


@pytest.mark.parametrize("name, fields, code", [
    ("plan", {"item": 1, "sprint": "june"}, "unknown_sprint"),
    ("plan", {"item": 9, "sprint": "june"}, "unknown_item"),
    ("sprint", {"sprint": "May"}, "unknown_sprint"),
    ("sprint", {"sprint": "june", "first": 0}, "bad_value"),
])
def test_sprint_refusals(sprinted, name, fields, code):
    assert do(sprinted, name, **fields) == refused(code)


def test_unknown_sprint_comes_before_archived(sprinted):
    do(sprinted, "close", item=1)
    do(sprinted, "archive", item=1)
    assert plan(sprinted, 1, "june") == refused("unknown_sprint")
    assert plan(sprinted, 1) == refused("archived")


@pytest.mark.parametrize("name, fields", [
    ("plan", {"item": 3, "sprint": "may"}),
    ("set_estimate", {"item": 1, "hours": 5}),
])
def test_sprint_full_changes_nothing(sprinted, name, fields):
    before = [(shown(sprinted, n), journal(sprinted, n)) for n in (1, 2, 3)]
    assert do(sprinted, name, **fields) == refused("sprint_full")
    assert before == [
        (shown(sprinted, n), journal(sprinted, n)) for n in (1, 2, 3)]


@pytest.mark.parametrize("name, fields", [
    ("reopen", {"item": 1}),
    ("set_parent", {"item": 3, "parent": 1}),
    ("create", {"title": "d", "parent": 1}),
])
def test_opening_again_can_fill_the_sprint(sprinted, name, fields):
    do(sprinted, "close", item=1)
    assert plan(sprinted, 3) == {"ok": True}
    assert do(sprinted, name, **fields) == refused("sprint_full")
    assert shown(sprinted)["state"] == "done"


def test_done_item_can_join_a_full_sprint(sprinted):
    do(sprinted, "close", item=3)
    assert plan(sprinted, 3) == {"ok": True}


def test_too_much_work_comes_before_sprint_full(sprinted):
    do(sprinted, "add_user", user="ann")
    set_limit(sprinted, 0)
    do(sprinted, "assign", item=3, user="ann")

    def later(command):
        sprinted._items[3].state = "doing"
        sprinted._items[3].sprint = "may"
        return {}

    sprinted._commands["later"] = later
    assert do(sprinted, "later") == refused("too_much_work")


def test_bulk_plan_is_refused_at_the_item_that_does_not_fit(sprinted):
    plan(sprinted, 1, None)
    plan(sprinted, 2, None)
    assert bulk(sprinted, [1, 2, 3], {"name": "plan", "sprint": "may"}) == {
        "ok": False, "error": "sprint_full", "item": 3}
    assert sprint(sprinted)["items"] == []


def test_sprint_commands_and_protection(protected):
    assert add_sprint(protected) == refused("not_allowed")
    assert add_sprint(protected, by="ann") == {"ok": True}
    assert plan(protected, 1, by="gus") == refused("not_allowed")
    assert sprint(protected)["items"] == []


def close_sprint(tracker, name="may", into="june", **fields):
    return do(tracker, "close_sprint", sprint=name, into=into, **fields)


@pytest.fixture
def closable(sprinted):
    """As `sprinted`, with item 1 done and an empty sprint `june`."""
    do(sprinted, "close", item=1)
    add_sprint(sprinted, "june")
    return sprinted


@pytest.mark.parametrize("into", ["june", None])
def test_close_sprint_moves_the_items_not_done(closable, into):
    assert close_sprint(closable, into=into) == {"ok": True}
    assert shown(closable, 1)["sprint"] == "may"
    assert shown(closable, 2)["sprint"] == into
    assert shown(closable, 3)["sprint"] is None
    assert journal(closable, 2)[0] == entry("sprint", "may", into)


def test_closed_sprint_can_still_be_read(closable):
    close_sprint(closable)
    assert sprint(closable) == {"items": [1], "hours": 0, "progress": 100}


@pytest.mark.parametrize("name, fields, code", [
    ("add_sprint", {"sprint": "may", "capacity": 1}, "exists"),
    ("plan", {"item": 3, "sprint": "may"}, "unknown_sprint"),
    ("plan", {"item": 1, "sprint": "may"}, "unknown_sprint"),
    ("close_sprint", {"sprint": "may", "into": None}, "unknown_sprint"),
    ("close_sprint", {"sprint": "june", "into": "may"}, "unknown_sprint"),
])
def test_closed_sprint_is_unknown_to_other_commands(
        closable, name, fields, code):
    close_sprint(closable)
    assert do(closable, name, **fields) == refused(code)
    assert sprint(closable, "june")["items"] == [2]


@pytest.mark.parametrize("name, into, code", [
    ("may", "may", "bad_value"),
    ("july", "july", "bad_value"),
    ("july", None, "unknown_sprint"),
    ("may", "july", "unknown_sprint"),
])
def test_close_sprint_refusals(closable, name, into, code):
    assert close_sprint(closable, name, into) == refused(code)
    assert shown(closable, 2)["sprint"] == "may"
    assert plan(closable, 3) == {"ok": True}


def test_close_sprint_into_a_sprint_without_room(closable):
    add_sprint(closable, "july", capacity=5)
    assert close_sprint(closable, into="july") == refused("sprint_full")
    assert shown(closable, 2)["sprint"] == "may"
    assert plan(closable, 3) == {"ok": True}


def test_closed_sprint_still_cannot_be_overfilled(closable):
    plan(closable, 2, None)
    close_sprint(closable)
    do(closable, "set_estimate", item=1, hours=11)
    assert do(closable, "reopen", item=1) == refused("sprint_full")


def test_close_sprint_needs_a_member(protected):
    add_sprint(protected, by="ann")
    assert close_sprint(protected, into=None, by="gus") == refused(
        "not_allowed")
    assert close_sprint(protected, into=None, by="ann") == {"ok": True}


def watch(tracker, item=1, user="ann", name="watch", **fields):
    return do(tracker, name, item=item, user=user, **fields)


def notices(tracker, user="ann", **fields):
    return do(tracker, "inbox", user=user, **fields)["notices"]


def notice(item, field):
    return {"item": item, "field": field}


@pytest.fixture
def watched(tracker):
    """Items 1 and 2, watched by `ann`; `bob` watches nothing."""
    for name in ("ann", "bob"):
        do(tracker, "add_user", user=name)
    for number in (1, 2):
        do(tracker, "create", title="a")
        watch(tracker, number)
    return tracker


def test_watcher_is_told_of_each_entry_newest_first(watched):
    do(watched, "start", item=2, by="bob")
    do(watched, "set_priority", item=1, priority=5)
    assert notices(watched) == [notice(1, "priority"), notice(2, "state")]
    assert notices(watched, first=1) == [notice(1, "priority")]
    assert notices(watched, "bob") == []


def test_own_commands_give_no_notice(watched):
    do(watched, "start", item=1, by="ann")
    assert notices(watched) == []


def test_watching_twice_and_unwatching_twice(watched):
    assert watch(watched) == {"ok": True}
    do(watched, "start", item=1)
    assert notices(watched) == [notice(1, "state")]
    assert watch(watched, name="unwatch") == {"ok": True}
    assert watch(watched, name="unwatch") == {"ok": True}
    do(watched, "close", item=1)
    assert notices(watched) == [notice(1, "state")]


def test_only_entries_written_while_watching_count(watched):
    watch(watched, name="unwatch")
    do(watched, "start", item=1)
    watch(watched)
    assert notices(watched) == []


def test_one_command_on_several_items_goes_by_item_number(watched):
    do(watched, "bulk", items=[2, 1],
       change={"do": "set_priority", "priority": 1})
    assert notices(watched) == [notice(1, "priority"), notice(2, "priority")]


def test_changes_that_follow_from_a_command_are_told(watched):
    do(watched, "close", item=1)
    do(watched, "set_parent", item=2, parent=1)
    assert notices(watched)[:2] == [notice(1, "state"), notice(2, "parent")]


def test_refused_bulk_leaves_watching_and_inbox_alone(watched):
    change = {"do": "unwatch", "user": "ann"}
    assert do(watched, "bulk", items=[1, 9], change=change)["ok"] is False
    do(watched, "start", item=1)
    assert notices(watched) == [notice(1, "state")]


def test_notices_of_archived_items_are_hidden(watched):
    do(watched, "close", item=1)
    do(watched, "archive", item=1)
    assert notices(watched) == []
    assert watch(watched) == refused("archived")
    assert watch(watched, name="unwatch") == refused("archived")
    do(watched, "unarchive", item=1)
    assert notices(watched) == [
        notice(1, "archived"), notice(1, "archived"), notice(1, "state")]


@pytest.mark.parametrize("name", ["watch", "unwatch"])
def test_watch_refusals(watched, name):
    assert watch(watched, 9, "eve", name) == refused("unknown_item")
    assert watch(watched, 1, "eve", name) == refused("unknown_user")


def test_inbox_refusals(watched):
    assert do(watched, "inbox", user="eve") == refused("unknown_user")
    assert do(watched, "inbox", user="ann", first=0) == refused("bad_value")


def test_guests_may_watch_and_unwatch(watched):
    do(watched, "set_role", user="bob", role="guest")
    do(watched, "protect", on=True)
    assert watch(watched, user="bob", by="bob") == {"ok": True}
    assert watch(watched, user="bob", name="unwatch", by="bob") == {"ok": True}
    assert watch(watched) == refused("not_allowed")
    assert notices(watched) == []


@pytest.fixture
def owned(tracker):
    """Item 1 is being done by ann, item 2 is done, archived and ann's."""
    do(tracker, "add_user", user="ann")
    do(tracker, "add_user", user="bob")
    for number, title in enumerate(["a", "b"], 1):
        do(tracker, "create", title=title)
        do(tracker, "assign", item=number, user="ann")
    do(tracker, "start", item=1)
    do(tracker, "close", item=2)
    do(tracker, "archive", item=2)
    return tracker


def remove_ann(tracker, **fields):
    return do(tracker, "remove_user", user="ann", **fields)


def assignee_of(tracker, number):
    return do(tracker, "show", item=number)["assignee"]


def test_removing_a_user_unassigns_all_but_archived_items(owned):
    assert remove_ann(owned, by="bob") == {"ok": True}
    assert assignee_of(owned, 1) is None
    assert assignee_of(owned, 2) == "ann"
    assert do(owned, "journal", item=1)["entries"][0] == {
        "field": "assignee", "from": "ann", "to": None, "by": "bob"}
    assert do(owned, "load", user="ann") == refused("unknown_user")
    assert remove_ann(owned) == refused("unknown_user")


def test_new_user_of_the_same_name_has_nothing_of_the_old_one(owned):
    do(owned, "set_role", user="ann", role="guest")
    do(owned, "set_limit", user="ann", limit=0)
    do(owned, "watch", item=1, user="ann")
    do(owned, "watch", item=1, user="bob")
    do(owned, "set_priority", item=1, priority=5)
    remove_ann(owned)
    assert do(owned, "add_user", user="ann") == {"ok": True}
    assert notices(owned) == []
    do(owned, "set_priority", item=1, priority=1)
    assert notices(owned) == []
    assert notices(owned, "bob")[0] == notice(1, "priority")
    assert do(owned, "set_role", user="ann", role="member")["before"] == "member"
    assert do(owned, "set_limit", user="ann", limit=None)["before"] is None


@pytest.mark.parametrize("reused", [False, True])
def test_unarchived_item_of_a_removed_user_goes_to_nobody(owned, reused):
    remove_ann(owned)
    if reused:
        do(owned, "add_user", user="ann")
    assert do(owned, "unarchive", item=2) == {"ok": True}
    assert assignee_of(owned, 2) is None
    if reused:
        do(owned, "assign", item=2, user="ann")
        do(owned, "close", item=1)
        do(owned, "reopen", item=2)
        do(owned, "close", item=2)
        do(owned, "archive", item=2)
        do(owned, "unarchive", item=2)
        assert assignee_of(owned, 2) == "ann"


def test_only_members_may_remove_users_while_protected(owned):
    do(owned, "set_role", user="bob", role="guest")
    do(owned, "protect", on=True)
    assert remove_ann(owned, by="bob") == refused("not_allowed")
    assert remove_ann(owned) == refused("not_allowed")
    assert remove_ann(owned, by="ann") == {"ok": True}


def test_remove_user_cannot_be_given_in_bulk(owned):
    change = {"do": "remove_user", "user": "ann"}
    assert do(owned, "bulk", items=[1], change=change) == refused("bad_value")


@pytest.fixture
def labelled(tracker):
    """Items 1 to 3 are labelled "outside"; 2 also "garden", 3 is archived."""
    for number, title in enumerate(["a", "b", "c", "d"], 1):
        do(tracker, "create", title=title)
    for number in [1, 2, 3]:
        do(tracker, "add_label", item=number, label="outside")
    do(tracker, "add_label", item=2, label="garden")
    do(tracker, "add_label", item=2, label="tall")
    do(tracker, "close", item=3)
    do(tracker, "archive", item=3)
    return tracker


def renaming(label="outside", name="garden"):
    return {"do": "rename_label", "label": label, "name": name}


def rename(tracker, label="outside", name="garden", **fields):
    # Not through `do`, whose parameter `name` is also a field here.
    return tracker.handle({**renaming(label, name), **fields})


def labels_of_all(tracker):
    return [do(tracker, "show", item=number)["labels"]
            for number in [1, 2, 3, 4]]


def test_rename_label_on_all_items_but_archived_ones(labelled):
    assert rename(labelled) == {"ok": True}
    assert labels_of_all(labelled) == [
        ["garden"], ["garden", "tall"], ["outside"], []]


def test_rename_label_also_on_done_items_and_keeps_order(labelled):
    do(labelled, "close", item=2)
    rename(labelled, name="zoo")
    assert labels_of_all(labelled)[1] == ["garden", "tall", "zoo"]


def test_rename_label_cleans_both_labels(labelled):
    assert rename(labelled, " OutSide\n", " Lawn ") == {"ok": True}
    assert labels_of_all(labelled)[0] == ["lawn"]


@pytest.mark.parametrize("label, name", [
    ("outside", "outside"), ("outside", " OUTSIDE "), ("unused", "garden")])
def test_rename_label_that_changes_nothing(labelled, label, name):
    before = labels_of_all(labelled)
    assert rename(labelled, label, name) == {"ok": True}
    assert labels_of_all(labelled) == before


@pytest.mark.parametrize("field", ["label", "name"])
@pytest.mark.parametrize("bad", ["", " \t", "a" * 13])
def test_rename_label_refuses_bad_labels(labelled, field, bad):
    before = labels_of_all(labelled)
    assert rename(labelled, **{field: bad}) == refused("bad_value")
    assert labels_of_all(labelled) == before


def test_rename_label_writes_journal_and_notices(labelled):
    do(labelled, "add_user", user="ann")
    do(labelled, "add_user", user="bob")
    do(labelled, "watch", item=1, user="ann")
    do(labelled, "watch", item=2, user="ann")
    rename(labelled, by="bob")
    assert do(labelled, "journal", item=1)["entries"][0] == {
        "field": "labels", "from": ["outside"], "to": ["garden"], "by": "bob"}
    assert notices(labelled) == [notice(1, "labels"), notice(2, "labels")]


def test_only_members_may_rename_labels_while_protected(labelled):
    do(labelled, "add_user", user="ann")
    do(labelled, "add_user", user="bob")
    do(labelled, "set_role", user="bob", role="guest")
    do(labelled, "protect", on=True)
    assert rename(labelled) == refused("not_allowed")
    assert rename(labelled, by="bob") == refused("not_allowed")
    assert rename(labelled, by="ann") == {"ok": True}


def test_rename_label_cannot_be_given_in_bulk(labelled):
    assert do(labelled, "bulk", items=[1], change=renaming()) == refused(
        "bad_value")
