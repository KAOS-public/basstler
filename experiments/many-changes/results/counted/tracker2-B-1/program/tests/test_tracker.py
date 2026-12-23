import pytest

from tracker import Tracker


@pytest.fixture
def tracker():
    return Tracker()


def run(tracker, do, **fields):
    return tracker.handle({"do": do, **fields})


def refused(code):
    return {"ok": False, "error": code}


def test_create_numbers_items_from_one(tracker):
    assert run(tracker, "create", title="a") == {"ok": True, "item": 1}
    assert run(tracker, "create", title="b") == {"ok": True, "item": 2}


def test_show_answers_all_fields_with_stripped_title(tracker):
    run(tracker, "create", title=" \t Paint the door \n")
    assert run(tracker, "show", item=1) == {
        "ok": True, "item": 1, "title": "Paint the door", "state": "open",
        "priority": 3, "labels": [], "assignee": None,
        "blocked_by": [], "parent": None, "archived": False,
        "estimate": 0, "sprint": None}


def test_title_may_be_longer_than_a_name(tracker):
    run(tracker, "create", title="x" * 100)
    assert run(tracker, "show", item=1)["title"] == "x" * 100


@pytest.mark.parametrize("title", ["", "   ", "\t\n"])
def test_empty_title_is_refused_and_takes_no_number(tracker, title):
    assert run(tracker, "create", title=title) == refused("bad_value")
    assert run(tracker, "list") == {"ok": True, "items": []}
    assert run(tracker, "create", title="a")["item"] == 1


def test_close_and_reopen(tracker):
    run(tracker, "create", title="a")
    assert run(tracker, "close", item=1) == {"ok": True}
    assert run(tracker, "show", item=1)["state"] == "done"
    assert run(tracker, "reopen", item=1) == {"ok": True}
    assert run(tracker, "show", item=1)["state"] == "open"


def test_close_done_item_is_refused(tracker):
    run(tracker, "create", title="a")
    run(tracker, "close", item=1)
    assert run(tracker, "close", item=1) == refused("wrong_state")
    assert run(tracker, "show", item=1)["state"] == "done"


def test_reopen_open_item_is_refused(tracker):
    run(tracker, "create", title="a")
    assert run(tracker, "reopen", item=1) == refused("wrong_state")
    assert run(tracker, "show", item=1)["state"] == "open"


def test_list_answers_all_items_in_order(tracker):
    run(tracker, "create", title="a")
    run(tracker, "create", title="b")
    run(tracker, "close", item=2)
    assert run(tracker, "list") == {"ok": True, "items": [
        {"item": 1, "title": "a", "state": "open", "priority": 3},
        {"item": 2, "title": "b", "state": "done", "priority": 3}]}


@pytest.mark.parametrize("do", [
    "show", "start", "close", "reopen", "set_priority", "journal",
    "edit", "add_label", "remove_label", "block", "unblock", "set_parent",
    "set_estimate"])
@pytest.mark.parametrize("number", [0, -1, 2])
def test_unknown_item(tracker, do, number):
    run(tracker, "create", title="a")
    answer = run(
        tracker, do, item=number, blocker=1, priority=1, title="b", label="x",
        parent=None, hours=1)
    assert answer == refused("unknown_item")


def test_unknown_command_comes_before_other_errors(tracker):
    answer = run(tracker, "delete", item=9, title="")
    assert answer == refused("unknown_command")


def test_changing_an_answer_does_not_change_the_item(tracker):
    run(tracker, "create", title="a")
    run(tracker, "show", item=1)["title"] = "changed"
    assert run(tracker, "show", item=1)["title"] == "a"


def test_start_open_item(tracker):
    run(tracker, "create", title="a")
    assert run(tracker, "start", item=1) == {"ok": True}
    assert run(tracker, "show", item=1)["state"] == "doing"


@pytest.mark.parametrize("before, state", [
    (["start"], "doing"), (["close"], "done")])
def test_start_is_refused_unless_open(tracker, before, state):
    run(tracker, "create", title="a")
    for do in before:
        run(tracker, do, item=1)
    assert run(tracker, "start", item=1) == refused("wrong_state")
    assert run(tracker, "show", item=1)["state"] == state


def test_close_works_from_doing(tracker):
    run(tracker, "create", title="a")
    run(tracker, "start", item=1)
    assert run(tracker, "close", item=1) == {"ok": True}
    assert run(tracker, "show", item=1)["state"] == "done"


def test_reopen_doing_item_is_refused(tracker):
    run(tracker, "create", title="a")
    run(tracker, "start", item=1)
    assert run(tracker, "reopen", item=1) == refused("wrong_state")
    assert run(tracker, "show", item=1)["state"] == "doing"


@pytest.fixture
def mixed(tracker):
    """Items 1 to 6, in the states open, doing, done, open, doing, done."""
    for number in range(1, 7):
        run(tracker, "create", title="a")
        if number % 3 == 2:
            run(tracker, "start", item=number)
        if number % 3 == 0:
            run(tracker, "close", item=number)
    return tracker


def listed(tracker, **fields):
    return [entry["item"] for entry in run(tracker, "list", **fields)["items"]]


@pytest.mark.parametrize("state, numbers", [
    ("open", [1, 4]), ("doing", [2, 5]), ("done", [3, 6])])
def test_list_by_state(mixed, state, numbers):
    assert listed(mixed, state=state) == numbers


@pytest.mark.parametrize("first, numbers", [
    (1, [1]), (2, [1, 2]), (2.0, [1, 2]), (99, [1, 2, 3, 4, 5, 6])])
def test_list_first(mixed, first, numbers):
    assert listed(mixed, first=first) == numbers


def test_first_counts_after_the_state_filter(mixed):
    assert listed(mixed, state="doing", first=1) == [2]


@pytest.mark.parametrize("fields", [
    {"state": "closed"}, {"state": ""}, {"state": " open"},
    {"state": "Open"}, {"state": None},
    {"first": 0}, {"first": -1}, {"first": 1.5}, {"first": "1"},
    {"first": True}, {"first": None}, {"first": float("inf")},
])
def test_list_bad_value(tracker, fields):
    assert run(tracker, "list", **fields) == refused("bad_value")


@pytest.mark.parametrize("do", [
    "create", "start", "close", "reopen", "set_priority", "edit",
    "add_label", "remove_label", "set_parent"])
def test_first_does_not_concern_other_commands(tracker, do):
    run(tracker, "create", title="a")
    if do == "reopen":
        run(tracker, "close", item=1)
    answer = run(
        tracker, do, item=1, title="b", priority=1, label="x", first=0,
        parent=None)
    assert answer["ok"]


def priority_of(tracker, number):
    return run(tracker, "show", item=number)["priority"]


def test_set_priority_answers_the_priority_before(tracker):
    run(tracker, "create", title="a")
    assert run(tracker, "set_priority", item=1, priority=1) == {
        "ok": True, "before": 3}
    assert run(tracker, "set_priority", item=1, priority=5) == {
        "ok": True, "before": 1}
    assert run(tracker, "set_priority", item=1, priority=5) == {
        "ok": True, "before": 5}
    assert priority_of(tracker, 1) == 5


def test_set_priority_takes_a_whole_float_as_int(tracker):
    run(tracker, "create", title="a")
    run(tracker, "set_priority", item=1, priority=2.0)
    assert type(priority_of(tracker, 1)) is int
    assert priority_of(tracker, 1) == 2


@pytest.mark.parametrize("do", ["start", "close"])
def test_set_priority_works_in_every_state(tracker, do):
    run(tracker, "create", title="a")
    run(tracker, do, item=1)
    assert run(tracker, "set_priority", item=1, priority=4)["ok"]
    assert priority_of(tracker, 1) == 4


@pytest.mark.parametrize("priority", [
    0, 6, -1, 2.5, "2", True, None, float("inf"), float("nan")])
@pytest.mark.parametrize("number", [1, 9])
def test_set_priority_bad_value(tracker, priority, number):
    run(tracker, "create", title="a")
    answer = run(tracker, "set_priority", item=number, priority=priority)
    assert answer == refused("bad_value")
    assert priority_of(tracker, 1) == 3


def test_list_is_sorted_by_priority_then_number(mixed):
    for number, priority in [(6, 5), (5, 4), (2, 4), (1, 1)]:
        run(mixed, "set_priority", item=number, priority=priority)
    assert listed(mixed) == [6, 2, 5, 3, 4, 1]
    assert listed(mixed, first=2) == [6, 2]
    assert listed(mixed, state="open") == [4, 1]
    assert run(mixed, "list", first=1)["items"] == [
        {"item": 6, "title": "a", "state": "done", "priority": 5}]


def entry(field, old, new):
    return {"field": field, "from": old, "to": new, "by": None}


def journal(tracker, number=1, **fields):
    return run(tracker, "journal", item=number, **fields)["entries"]


def test_creating_writes_nothing(tracker):
    run(tracker, "create", title="a")
    run(tracker, "create", title="b")
    assert run(tracker, "journal", item=1) == {"ok": True, "entries": []}
    assert journal(tracker, 2) == []


def test_journal_begins_with_the_last_command(tracker):
    run(tracker, "create", title="a")
    for do in ["start", "close", "reopen"]:
        run(tracker, do, item=1)
    run(tracker, "set_priority", item=1, priority=1)
    assert journal(tracker) == [
        entry("priority", 3, 1),
        entry("state", "done", "open"),
        entry("state", "doing", "done"),
        entry("state", "open", "doing")]
    assert journal(tracker, first=2) == journal(tracker)[:2]


def test_each_item_has_its_own_journal(tracker):
    run(tracker, "create", title="a")
    run(tracker, "create", title="b")
    run(tracker, "start", item=2)
    assert journal(tracker, 1) == []
    assert journal(tracker, 2) == [entry("state", "open", "doing")]


@pytest.mark.parametrize("do, fields", [
    ("set_priority", {"priority": 3}), ("set_priority", {"priority": 9}),
    ("reopen", {}), ("show", {}), ("list", {}), ("journal", {})])
def test_no_entry_without_a_change(tracker, do, fields):
    run(tracker, "create", title="a")
    run(tracker, do, item=1, **fields)
    assert journal(tracker) == []


@pytest.mark.parametrize("number", [1, 9])
def test_journal_checks_first_before_the_item(tracker, number):
    answer = run(tracker, "journal", item=number, first=0)
    assert answer == refused("bad_value")


def test_changing_a_journal_answer_does_not_change_the_journal(tracker):
    run(tracker, "create", title="a")
    run(tracker, "start", item=1)
    journal(tracker)[0]["to"] = "changed"
    assert journal(tracker) == [entry("state", "open", "doing")]


def test_commands_added_later_are_recorded(tracker):
    """A made-up command changing several fields of items it does not name."""
    def rework(command):
        for item in tracker._items.values():
            item["title"] = "temporary"
            item.update(title="new", state="done", priority=3)
            item["tags"].append("x")
        return {}

    run(tracker, "create", title="old")
    run(tracker, "create", title="new")
    for item in tracker._items.values():
        item["tags"] = []
    tracker._commands["rework"] = rework
    run(tracker, "rework")
    assert journal(tracker, 1) == [
        entry("state", "open", "done"),
        entry("tags", [], ["x"]),
        entry("title", "old", "new")]
    assert journal(tracker, 2) == [
        entry("state", "open", "done"), entry("tags", [], ["x"])]


def labels_of(tracker, **fields):
    return run(tracker, "show", item=1, **fields)["labels"]


@pytest.fixture
def one(tracker):
    run(tracker, "create", title="a")
    return tracker


@pytest.mark.parametrize("before", [[], ["start"], ["close"]])
def test_edit_changes_the_title_in_every_state(one, before):
    for do in before:
        run(one, do, item=1)
    answer = run(one, "edit", item=1, title="  Paint both doors ")
    assert answer == {"ok": True}
    assert run(one, "show", item=1)["title"] == "Paint both doors"
    assert journal(one)[0] == entry("title", "a", "Paint both doors")


@pytest.mark.parametrize("number", [1, 9])
def test_edit_refuses_an_empty_title(one, number):
    answer = run(one, "edit", item=number, title=" \t")
    assert answer == refused("bad_value")
    assert run(one, "show", item=1)["title"] == "a"


def test_edit_to_the_same_title_writes_nothing(one):
    run(one, "edit", item=1, title=" a ")
    assert journal(one) == []


def test_labels_are_cleaned_sorted_and_unique(one):
    for label in [" Outside\n", "door", "OUTSIDE"]:
        assert run(one, "add_label", item=1, label=label) == {"ok": True}
    assert labels_of(one) == ["door", "outside"]
    assert journal(one) == [
        entry("labels", ["outside"], ["door", "outside"]),
        entry("labels", [], ["outside"])]


def test_remove_label(one):
    run(one, "add_label", item=1, label="Outside")
    assert run(one, "remove_label", item=1, label="door") == {"ok": True}
    assert len(journal(one)) == 1
    answer = run(one, "remove_label", item=1, label=" OutSide ")
    assert answer == {"ok": True}
    assert labels_of(one) == []
    assert journal(one)[0] == entry("labels", ["outside"], [])


@pytest.mark.parametrize("do", ["add_label", "remove_label"])
@pytest.mark.parametrize("label", ["", "  ", "x" * 13])
@pytest.mark.parametrize("number", [1, 9])
def test_bad_label(one, do, label, number):
    assert run(one, do, item=number, label=label) == refused("bad_value")
    assert labels_of(one) == []


def test_label_length_is_counted_without_outer_white_space(one):
    run(one, "add_label", item=1, label="  " + "x" * 12 + "  ")
    assert labels_of(one) == ["x" * 12]


def test_show_first_cuts_the_labels_only(one):
    for label in ["c", "a", "b"]:
        run(one, "add_label", item=1, label=label)
    whole = run(one, "show", item=1)
    assert run(one, "show", item=1, first=2) == {**whole, "labels": ["a", "b"]}
    assert labels_of(one, first=9) == ["a", "b", "c"]
    assert labels_of(one) == ["a", "b", "c"]
    assert len(journal(one)) == 3


@pytest.mark.parametrize("number", [1, 9])
def test_show_checks_first_before_the_item(one, number):
    assert run(one, "show", item=number, first=0) == refused("bad_value")


def test_list_does_not_answer_labels(one):
    run(one, "add_label", item=1, label="x")
    assert "labels" not in run(one, "list")["items"][0]


def test_changing_listed_labels_in_answers_changes_nothing(one):
    run(one, "add_label", item=1, label="x")
    labels_of(one).append("y")
    journal(one)[0]["to"].append("y")
    assert labels_of(one) == ["x"]
    assert journal(one) == [entry("labels", [], ["x"])]


def assignee_of(tracker):
    return run(tracker, "show", item=1)["assignee"]


@pytest.fixture
def staffed(one):
    """Item 1 and the user ann."""
    run(one, "add_user", user="ann")
    return one


def test_new_item_is_assigned_to_nobody(one):
    assert assignee_of(one) is None


def test_add_user_answers_ok_and_writes_nothing(one):
    assert run(one, "add_user", user="ann") == {"ok": True}
    assert journal(one) == []


@pytest.mark.parametrize("name", ["ann", "  ann\n"])
def test_name_in_use_is_refused(staffed, name):
    assert run(staffed, "add_user", user=name) == refused("exists")


def test_user_names_keep_their_case(staffed):
    assert run(staffed, "add_user", user="Ann") == {"ok": True}


@pytest.mark.parametrize("name", ["", "  ", "x" * 13])
@pytest.mark.parametrize("do", ["add_user", "assign"])
@pytest.mark.parametrize("number", [1, 9])
def test_bad_user_name(one, name, do, number):
    answer = run(one, do, item=number, user=name)
    assert answer == refused("bad_value")


def test_longest_user_name_is_counted_without_white_space(one):
    name = "x" * 12
    assert run(one, "add_user", user=f"  {name}  ") == {"ok": True}
    assert run(one, "assign", item=1, user=name) == {"ok": True}


@pytest.mark.parametrize("before", [[], ["start"], ["close"]])
def test_assign_and_unassign_in_every_state(staffed, before):
    for do in before:
        run(staffed, do, item=1)
    assert run(staffed, "assign", item=1, user=" ann ") == {"ok": True}
    assert assignee_of(staffed) == "ann"
    assert run(staffed, "assign", item=1, user=None) == {"ok": True}
    assert assignee_of(staffed) is None
    assert journal(staffed)[:2] == [
        entry("assignee", "ann", None), entry("assignee", None, "ann")]


def test_assigning_the_same_again_writes_nothing(staffed):
    run(staffed, "assign", item=1, user=None)
    run(staffed, "assign", item=1, user="ann")
    run(staffed, "assign", item=1, user="ann")
    assert journal(staffed) == [entry("assignee", None, "ann")]


def test_unknown_user_changes_nothing(staffed):
    run(staffed, "assign", item=1, user="ann")
    answer = run(staffed, "assign", item=1, user="bob")
    assert answer == refused("unknown_user")
    assert assignee_of(staffed) == "ann"
    assert len(journal(staffed)) == 1


@pytest.mark.parametrize("user", ["bob", "ann", None])
def test_unknown_item_comes_before_unknown_user(staffed, user):
    answer = run(staffed, "assign", item=9, user=user)
    assert answer == refused("unknown_item")


def test_list_does_not_answer_the_assignee(staffed):
    run(staffed, "assign", item=1, user="ann")
    assert "assignee" not in run(staffed, "list")["items"][0]


def test_first_does_not_concern_the_user_commands(one):
    assert run(one, "add_user", user="ann", first=0) == {"ok": True}
    assert run(one, "assign", item=1, user="ann", first=0) == {"ok": True}


@pytest.fixture
def three(tracker):
    for title in "abc":
        run(tracker, "create", title=title)
    return tracker


def block(tracker, item, by):
    return run(tracker, "block", item=item, blocker=by)


def shown(tracker, number):
    return run(tracker, "show", item=number)


def test_blockers_are_listed_smallest_first_and_once(three):
    assert block(three, 1, 3) == {"ok": True}
    assert block(three, 1, 2) == {"ok": True}
    assert block(three, 1, 2) == {"ok": True}
    assert shown(three, 1)["blocked_by"] == [2, 3]
    assert journal(three) == [
        entry("blocked_by", [3], [2, 3]), entry("blocked_by", [], [3])]


def test_unblock_takes_back_and_accepts_what_does_not_block(three):
    block(three, 1, 2)
    for by in (2, 2, 3):
        assert run(three, "unblock", item=1, blocker=by) == {"ok": True}
    assert shown(three, 1)["blocked_by"] == []
    assert len(journal(three)) == 2


@pytest.mark.parametrize("do", ["block", "unblock"])
def test_unknown_blocker(three, do):
    assert run(three, do, item=1, blocker=9) == refused("unknown_item")


def test_done_item_gets_no_new_blocker(three):
    block(three, 1, 2)
    run(three, "close", item=2)
    run(three, "close", item=1)
    assert block(three, 1, 3) == refused("wrong_state")
    assert block(three, 1, 1) == refused("wrong_state")
    assert block(three, 1, 2) == {"ok": True}
    assert run(three, "unblock", item=1, blocker=2) == {"ok": True}
    assert shown(three, 1)["blocked_by"] == []


@pytest.mark.parametrize("item, by", [(1, 1), (2, 1), (3, 1)])
def test_no_item_waits_for_itself(three, item, by):
    block(three, 1, 2)
    block(three, 2, 3)
    before = shown(three, item)
    assert block(three, item, by) == refused("cycle")
    assert shown(three, item) == before


def test_done_blockers_still_count_for_cycles(three):
    block(three, 1, 2)
    run(three, "close", item=2)
    assert block(three, 3, 1) == {"ok": True}
    assert block(three, 2, 3) == refused("wrong_state")
    run(three, "reopen", item=2)
    assert block(three, 2, 3) == refused("cycle")


def test_long_chain_is_checked(tracker):
    for number in range(1, 1201):
        run(tracker, "create", title="a")
        if number > 1:
            tracker._items[number]["blocked_by"] = [number - 1]
    assert block(tracker, 1, 1200) == refused("cycle")


def test_waiting_item_cannot_be_closed_until_blockers_are_done(three):
    block(three, 1, 2)
    block(three, 1, 3)
    run(three, "close", item=2)
    assert run(three, "close", item=1) == refused("blocked")
    assert shown(three, 1)["state"] == "open"
    assert len(journal(three)) == 2
    run(three, "close", item=3)
    assert run(three, "close", item=1) == {"ok": True}


@pytest.mark.parametrize("give", [
    {"do": "start", "item": 1},
    {"do": "bulk", "items": [1], "change": {"do": "start"}},
])
def test_waiting_item_may_be_doing_but_not_done(three, give):
    block(three, 1, 2)
    assert three.handle(give) == {"ok": True}
    assert shown(three, 1)["state"] == "doing"
    assert run(three, "close", item=1) == refused("blocked")
    assert shown(three, 1)["state"] == "doing"


def test_doing_item_can_be_blocked_but_not_closed(three):
    run(three, "start", item=1)
    assert block(three, 1, 2) == {"ok": True}
    assert run(three, "start", item=1) == refused("wrong_state")
    assert run(three, "close", item=1) == refused("blocked")
    assert shown(three, 1)["state"] == "doing"


def test_only_direct_blockers_count(three):
    block(three, 2, 3)
    run(three, "close", item=3)
    run(three, "close", item=2)
    run(three, "reopen", item=3)
    block(three, 1, 2)
    assert run(three, "close", item=1) == {"ok": True}


def test_commands_added_later_cannot_break_the_waiting_rules(three):
    def finish_all(command):
        three._users["ann"] = "member"
        for item in three._items.values():
            item["state"] = "done" if item["item"] != 2 else "open"
        return {}

    def tie(command):
        three._items[2]["blocked_by"] = [1]
        return {}

    three._commands.update(finish_all=finish_all, tie=tie)
    block(three, 1, 2)
    assert run(three, "finish_all") == refused("blocked")
    assert [shown(three, n)["state"] for n in (1, 2, 3)] == ["open"] * 3
    assert run(three, "add_user", user="ann") == {"ok": True}
    assert run(three, "tie") == refused("cycle")
    assert shown(three, 2)["blocked_by"] == []


def test_show_first_cuts_both_lists(three):
    block(three, 1, 3)
    block(three, 1, 2)
    run(three, "add_label", item=1, label="y")
    run(three, "add_label", item=1, label="x")
    answer = run(three, "show", item=1, first=1)
    assert (answer["labels"], answer["blocked_by"]) == (["x"], [2])


def test_list_does_not_answer_blockers(three):
    block(three, 1, 2)
    assert "blocked_by" not in run(three, "list")["items"][0]


def set_parent(tracker, item, parent):
    return run(tracker, "set_parent", item=item, parent=parent)


def states(tracker):
    return [shown(tracker, number)["state"] for number in (1, 2, 3)]


@pytest.fixture
def nested(three):
    """Item 3 is a part of item 2, which is a part of item 1."""
    set_parent(three, 2, 1)
    set_parent(three, 3, 2)
    return three


def close_all(tracker):
    for number in (3, 2, 1):
        assert run(tracker, "close", item=number) == {"ok": True}


def test_set_parent_answers_the_parent_before(three):
    assert set_parent(three, 2, 1) == {"ok": True, "before": None}
    assert set_parent(three, 2, 1) == {"ok": True, "before": 1}
    assert set_parent(three, 2, None) == {"ok": True, "before": 1}
    assert shown(three, 2)["parent"] is None
    assert journal(three, 2) == [
        entry("parent", 1, None), entry("parent", None, 1)]
    assert journal(three, 1) == []


def test_create_can_carry_a_parent(one):
    assert run(one, "create", title="b", parent=1) == {"ok": True, "item": 2}
    assert shown(one, 2)["parent"] == 1
    assert run(one, "create", title="c", parent=None)["item"] == 3
    assert shown(one, 3)["parent"] is None


@pytest.mark.parametrize("parent", [0, 2, 9])
def test_create_with_unknown_parent(one, parent):
    answer = run(one, "create", title="b", parent=parent)
    assert answer == refused("unknown_item")
    assert run(one, "create", title="b")["item"] == 2


def test_create_checks_the_title_before_the_parent(one):
    answer = run(one, "create", title=" ", parent=9)
    assert answer == refused("bad_value")


def test_unknown_parent(one):
    assert set_parent(one, 1, 9) == refused("unknown_item")


@pytest.mark.parametrize("item, parent", [(1, 1), (1, 2), (1, 3), (2, 3)])
def test_no_item_is_a_part_of_itself(nested, item, parent):
    before = shown(nested, item)
    assert set_parent(nested, item, parent) == refused("cycle")
    assert shown(nested, item) == before


def test_parts_and_blockers_are_separate_for_cycles(three):
    set_parent(three, 2, 1)
    assert block(three, 1, 2) == {"ok": True}


@pytest.mark.parametrize("before", [[], ["start"]])
def test_item_with_open_part_cannot_be_closed(nested, before):
    for do in before:
        run(nested, do, item=3)
    assert run(nested, "close", item=2) == refused("open_parts")
    assert shown(nested, 2)["state"] == "open"
    close_all(nested)


def test_item_with_open_part_can_be_started(nested):
    assert run(nested, "start", item=1) == {"ok": True}


def test_blocked_comes_before_open_parts(three):
    set_parent(three, 2, 1)
    block(three, 1, 3)
    assert run(three, "close", item=1) == refused("blocked")


def test_wrong_state_comes_before_open_parts(nested):
    close_all(nested)
    assert run(nested, "close", item=1) == refused("wrong_state")


def test_reopen_opens_all_items_above(nested):
    close_all(nested)
    assert run(nested, "reopen", item=3) == {"ok": True}
    assert states(nested) == ["open"] * 3
    assert journal(nested, 1)[0] == entry("state", "done", "open")


def test_doing_item_above_a_reopened_one_becomes_open(nested):
    run(nested, "close", item=3)
    run(nested, "close", item=2)
    run(nested, "start", item=1)
    run(nested, "reopen", item=3)
    assert states(nested) == ["open"] * 3


def test_reopening_a_part_of_a_doing_item_leaves_it(nested):
    run(nested, "close", item=3)
    run(nested, "start", item=2)
    run(nested, "start", item=1)
    run(nested, "reopen", item=3)
    assert states(nested) == ["doing", "doing", "open"]


def test_reopening_the_whole_leaves_the_parts(nested):
    close_all(nested)
    run(nested, "reopen", item=1)
    assert states(nested) == ["open", "done", "done"]


def test_set_parent_under_a_done_item_reopens_it(three):
    set_parent(three, 2, 1)
    run(three, "close", item=2)
    run(three, "close", item=1)
    assert set_parent(three, 3, 2) == {"ok": True, "before": None}
    assert states(three) == ["open"] * 3
    assert journal(three, 3) == [entry("parent", None, 2)]
    assert journal(three, 2)[0] == entry("state", "done", "open")


def test_done_part_or_removal_changes_no_state(three):
    run(three, "close", item=1)
    run(three, "close", item=2)
    set_parent(three, 2, 1)
    set_parent(three, 2, None)
    assert states(three) == ["done", "done", "open"]


def test_create_under_a_done_item_reopens_all_above(nested):
    close_all(nested)
    run(nested, "create", title="d", parent=3)
    assert states(nested) == ["open"] * 3
    assert journal(nested, 4) == []
    assert journal(nested, 3)[0] == entry("state", "done", "open")


def test_waiting_items_keep_their_state_when_parts_reopen(three):
    run(three, "close", item=1)
    block(three, 3, 1)
    run(three, "close", item=3)
    set_parent(three, 2, 1)
    assert states(three) == ["open", "open", "done"]


def test_commands_added_later_follow_the_part_rules(nested):
    def change(command):
        for number, state in command["states"].items():
            nested._items[number]["state"] = state
        return {}

    def knot(command):
        nested._items[1]["parent"] = 3
        return {}

    nested._commands.update(change=change, knot=knot)
    assert run(nested, "knot") == refused("cycle")
    answer = run(nested, "change", states={1: "done"})
    assert answer == refused("open_parts")
    run(nested, "change", states={1: "done", 2: "done", 3: "done"})
    answer = run(nested, "change", states={3: "doing"})
    assert answer == {"ok": True}
    assert states(nested) == ["open", "open", "doing"]
    run(nested, "change", states={3: "done", 2: "done", 1: "done"})
    run(nested, "create", title="d")
    set_parent(nested, 4, 3)
    answer = run(nested, "change", states={1: "done"})
    assert answer == refused("open_parts")


def test_closing_above_what_is_reopened_is_refused(nested):
    """A made-up command that closes item 1 and reopens a part far below."""
    def swap(command):
        nested._items[1]["state"] = "done"
        nested._items[3]["state"] = "open"
        return {}

    run(nested, "close", item=3)
    run(nested, "close", item=2)
    nested._commands["swap"] = swap
    assert run(nested, "swap") == refused("open_parts")
    assert states(nested) == ["open", "done", "done"]


def test_item_waiting_for_its_own_part_reopens_with_it(three):
    set_parent(three, 2, 1)
    block(three, 1, 2)
    block(three, 3, 2)
    for number in (2, 1, 3):
        run(three, "close", item=number)
    run(three, "reopen", item=2)
    assert states(three) == ["open", "open", "done"]


@pytest.fixture
def searchable(staffed):
    """Items 1 to 3; only item 1 has a label and an assignee."""
    run(staffed, "edit", item=1, title="Paint the Door")
    run(staffed, "create", title="Doorbell")
    run(staffed, "create", title="Window")
    run(staffed, "add_label", item=1, label="outside")
    run(staffed, "assign", item=1, user="ann")
    run(staffed, "close", item=2)
    run(staffed, "set_priority", item=3, priority=5)
    return staffed


def found(tracker, **conditions):
    answer = run(tracker, "search", **conditions)
    assert answer["ok"]
    return [item["item"] for item in answer["items"]]


@pytest.mark.parametrize("conditions, numbers", [
    ({}, [3, 1, 2]),
    ({"text": "dOOR"}, [1, 2]),
    ({"text": ""}, [3, 1, 2]),
    ({"text": "the "}, [1]),
    ({"text": "door "}, []),
    ({"label": " OutSide "}, [1]),
    ({"label": "inside"}, []),
    ({"state": "done"}, [2]),
    ({"assignee": " ann "}, [1]),
    ({"assignee": None}, [3, 2]),
    ({"text": "door", "label": "outside", "state": "open",
      "assignee": "ann"}, [1]),
    ({"text": "door", "state": "done", "assignee": None}, [2]),
    ({"text": "window", "label": "outside"}, []),
    ({"first": 2}, [3, 1]),
    ({"text": "door", "first": 1.0}, [1]),
])
def test_search(searchable, conditions, numbers):
    assert found(searchable, **conditions) == numbers


def test_search_answers_items_as_list_does(searchable):
    assert run(searchable, "search") == run(searchable, "list")


def test_search_ignores_case_beyond_ascii(tracker):
    run(tracker, "create", title="Straße fegen")
    assert found(tracker, text="STRASSE") == [1]


@pytest.mark.parametrize("conditions", [
    {"state": "closed"}, {"state": "Open"}, {"label": " "},
    {"label": "x" * 13}, {"assignee": ""}, {"assignee": "x" * 13},
    {"first": 0}, {"assignee": "bob", "state": "closed"},
    {"assignee": "bob", "first": 0},
])
def test_search_bad_value(searchable, conditions):
    assert run(searchable, "search", **conditions) == refused("bad_value")


@pytest.mark.parametrize("user", ["bob", "Ann"])
def test_search_unknown_user(searchable, user):
    answer = run(searchable, "search", assignee=user, text="nothing")
    assert answer == refused("unknown_user")


ARCHIVED = refused("archived")


@pytest.fixture
def archived(staffed):
    """Item 1 is archived; item 2 is open."""
    run(staffed, "create", title="other")
    run(staffed, "close", item=1)
    assert run(staffed, "archive", item=1) == {"ok": True}
    return staffed


def test_archive_and_unarchive_are_shown_and_journaled(archived):
    assert shown(archived, 1)["archived"] is True
    assert shown(archived, 2)["archived"] is False
    assert journal(archived)[0] == entry("archived", False, True)
    assert run(archived, "unarchive", item=1) == {"ok": True}
    assert shown(archived, 1)["archived"] is False
    assert shown(archived, 1)["state"] == "done"
    assert journal(archived)[0] == entry("archived", True, False)


@pytest.mark.parametrize("do", ["archive", "unarchive"])
def test_archive_commands_in_the_wrong_state(one, do):
    assert run(one, do, item=1) == refused("wrong_state")
    assert run(one, do, item=9) == refused("unknown_item")


def test_archived_item_is_in_no_list_or_search(archived):
    assert listed(archived) == [2]
    assert listed(archived, state="done") == []
    assert listed(archived, first=1) == [2]
    assert found(archived) == [2]
    run(archived, "unarchive", item=1)
    assert listed(archived) == [1, 2]


@pytest.mark.parametrize("do, fields", [
    ("archive", {"item": 1}),
    ("start", {"item": 1}),
    ("close", {"item": 1}),
    ("reopen", {"item": 1}),
    ("edit", {"item": 1, "title": "new"}),
    ("set_priority", {"item": 1, "priority": 1}),
    ("add_label", {"item": 1, "label": "a"}),
    ("remove_label", {"item": 1, "label": "a"}),
    ("assign", {"item": 1, "user": None}),
    ("block", {"item": 1, "blocker": 2}),
    ("block", {"item": 2, "blocker": 1}),
    ("block", {"item": 1, "blocker": 1}),
    ("unblock", {"item": 1, "blocker": 2}),
    ("unblock", {"item": 2, "blocker": 1}),
    ("set_parent", {"item": 1, "parent": None}),
    ("set_parent", {"item": 1, "parent": 2}),
    ("set_parent", {"item": 2, "parent": 1}),
    ("create", {"title": "part", "parent": 1}),
])
def test_naming_an_archived_item_is_refused(archived, do, fields):
    before = shown(archived, 1), shown(archived, 2), journal(archived)
    assert run(archived, do, **fields) == ARCHIVED
    assert (shown(archived, 1), shown(archived, 2), journal(archived)) == before
    assert run(archived, "show", item=3) == refused("unknown_item")


@pytest.mark.parametrize("do, fields, code", [
    ("edit", {"item": 1, "title": " "}, "bad_value"),
    ("assign", {"item": 1, "user": "nobody"}, "unknown_user"),
    ("block", {"item": 1, "blocker": 9}, "unknown_item"),
    ("set_parent", {"item": 9, "parent": 1}, "unknown_item"),
])
def test_earlier_errors_come_before_archived(archived, do, fields, code):
    assert run(archived, do, **fields) == refused(code)


@pytest.fixture
def buried(tracker):
    """1 is archived and has the done part 2; 3 is open."""
    for title in ("whole", "part", "other"):
        run(tracker, "create", title=title)
    set_parent(tracker, 2, 1)
    run(tracker, "close", item=2)
    run(tracker, "close", item=1)
    run(tracker, "archive", item=1)
    return tracker


@pytest.mark.parametrize("do, fields", [
    ("reopen", {"item": 2}),
    ("set_parent", {"item": 3, "parent": 2}),
    ("create", {"title": "new", "parent": 2}),
])
def test_reopening_an_archived_item_is_refused(buried, do, fields):
    before = [shown(buried, number) for number in (1, 2, 3)]
    assert run(buried, do, **fields) == ARCHIVED
    assert [shown(buried, number) for number in (1, 2, 3)] == before
    assert listed(buried) == [2, 3]


def test_archived_comes_before_cycle(buried):
    run(buried, "create", title="top")
    run(buried, "unarchive", item=1)
    set_parent(buried, 1, 4)
    run(buried, "archive", item=1)
    assert set_parent(buried, 4, 2) == ARCHIVED


def test_part_can_be_taken_out_of_an_archived_item(buried):
    assert set_parent(buried, 2, None) == {"ok": True, "before": 1}
    assert run(buried, "reopen", item=2) == {"ok": True}


def test_archived_item_counts_as_done_for_those_waiting(three):
    block(three, 2, 1)
    set_parent(three, 1, 3)
    run(three, "close", item=1)
    run(three, "archive", item=1)
    assert run(three, "close", item=2) == {"ok": True}
    assert run(three, "close", item=3) == {"ok": True}
    assert shown(three, 2)["blocked_by"] == [1]
