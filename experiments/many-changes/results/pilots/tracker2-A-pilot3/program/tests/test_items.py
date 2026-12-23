import pytest

from tracker import Tracker, User, percentage


def refused(code):
    return {"ok": False, "error": code}


@pytest.fixture
def tracker():
    return Tracker()


def create(tracker, title="Paint the door"):
    return tracker.answer({"do": "create", "title": title})


def on_item(tracker, do, number=1):
    return tracker.answer({"do": do, "item": number})


def listed(tracker, **fields):
    return tracker.answer({"do": "list", **fields})["items"]


def numbers(tracker, **fields):
    return [entry["item"] for entry in listed(tracker, **fields)]


@pytest.fixture
def one_of_each(tracker):
    """Items 1 to 4 in the states done, open, doing, open."""
    for title in "ABCD":
        create(tracker, title)
    on_item(tracker, "close", 1)
    on_item(tracker, "start", 3)
    return tracker


def test_create_numbers_items_from_one(tracker):
    assert create(tracker) == {"ok": True, "item": 1}
    assert create(tracker) == {"ok": True, "item": 2}


def test_show_answers_all_fields_with_trimmed_title(tracker):
    create(tracker, " \t Paint the door \n")
    assert on_item(tracker, "show") == {
        "ok": True, "item": 1, "title": "Paint the door", "state": "open",
        "priority": 3, "labels": [], "assignee": None, "blocked_by": [],
        "parent": None, "archived": False, "estimate": 0,
        "sprint": None}


@pytest.mark.parametrize("title", ["", "   ", "\t\n"])
def test_empty_title_is_refused_and_uses_no_number(tracker, title):
    assert create(tracker, title) == refused("bad_value")
    assert listed(tracker) == []
    assert create(tracker) == {"ok": True, "item": 1}


def test_close_and_reopen(tracker):
    create(tracker)
    assert on_item(tracker, "close") == {"ok": True}
    assert on_item(tracker, "show")["state"] == "done"
    assert on_item(tracker, "reopen") == {"ok": True}
    assert on_item(tracker, "show")["state"] == "open"


def test_close_of_done_item_is_refused(tracker):
    create(tracker)
    on_item(tracker, "close")
    assert on_item(tracker, "close") == refused("wrong_state")
    assert on_item(tracker, "show")["state"] == "done"


def test_reopen_of_open_item_is_refused(tracker):
    create(tracker)
    assert on_item(tracker, "reopen") == refused("wrong_state")
    assert on_item(tracker, "show")["state"] == "open"


@pytest.mark.parametrize("do", ["show", "start", "close", "reopen", "journal"])
def test_unknown_item(tracker, do):
    assert on_item(tracker, do, 7) == refused("unknown_item")


def test_list(tracker):
    assert tracker.answer({"do": "list"}) == {"ok": True, "items": []}
    create(tracker, "A")
    create(tracker, "B")
    on_item(tracker, "close", 2)
    assert listed(tracker) == [
        {"item": 1, "title": "A", "state": "open", "priority": 3},
        {"item": 2, "title": "B", "state": "done", "priority": 3}]


def test_unknown_command_comes_before_other_errors(tracker):
    command = {"do": "delete", "item": 9, "title": ""}
    assert tracker.answer(command) == refused("unknown_command")


def test_start_changes_open_to_doing(tracker):
    create(tracker)
    assert on_item(tracker, "start") == {"ok": True}
    assert on_item(tracker, "show")["state"] == "doing"


@pytest.mark.parametrize("before, do, state", [
    (["start"], "start", "doing"),
    (["start"], "reopen", "doing"),
    (["close"], "start", "done"),
])
def test_wrong_state_changes_nothing(tracker, before, do, state):
    create(tracker)
    for step in before:
        on_item(tracker, step)
    assert on_item(tracker, do) == refused("wrong_state")
    assert on_item(tracker, "show")["state"] == state


def test_close_works_from_doing(tracker):
    create(tracker)
    on_item(tracker, "start")
    assert on_item(tracker, "close") == {"ok": True}
    assert on_item(tracker, "show")["state"] == "done"


@pytest.mark.parametrize("state, expected", [
    ("open", [2, 4]), ("doing", [3]), ("done", [1])])
def test_list_by_state(one_of_each, state, expected):
    assert numbers(one_of_each, state=state) == expected


@pytest.mark.parametrize("state", ["closed", "OPEN", "", None, 1, ["open"]])
def test_list_with_other_state_is_refused(tracker, state):
    command = {"do": "list", "state": state}
    assert tracker.answer(command) == refused("bad_value")


@pytest.mark.parametrize("first, expected", [
    (1, [1]), (3, [1, 2, 3]), (4, [1, 2, 3, 4]), (10**30, [1, 2, 3, 4])])
def test_list_first(one_of_each, first, expected):
    assert numbers(one_of_each, first=first) == expected


def test_first_counts_after_the_state_filter(one_of_each):
    assert numbers(one_of_each, state="open", first=1) == [2]


@pytest.mark.parametrize("first", [0, -1, 1.5, 2.0, "2", True, None, [1]])
def test_bad_first_is_refused(tracker, first):
    command = {"do": "list", "first": first}
    assert tracker.answer(command) == refused("bad_value")


def set_priority(tracker, number, priority):
    command = {"do": "set_priority", "item": number, "priority": priority}
    return tracker.answer(command)


def test_set_priority_answers_the_value_before(tracker):
    create(tracker)
    assert set_priority(tracker, 1, 1) == {"ok": True, "before": 3}
    assert set_priority(tracker, 1, 5) == {"ok": True, "before": 1}
    assert set_priority(tracker, 1, 5) == {"ok": True, "before": 5}
    assert on_item(tracker, "show")["priority"] == 5


@pytest.mark.parametrize("priority", [0, 6, -1, 2.0, 2.5, "2", True, None, [2]])
def test_bad_priority_is_refused_and_changes_nothing(tracker, priority):
    create(tracker)
    assert set_priority(tracker, 1, priority) == refused("bad_value")
    assert on_item(tracker, "show")["priority"] == 3


def test_set_priority_of_unknown_item(tracker):
    assert set_priority(tracker, 7, 2) == refused("unknown_item")


def test_bad_priority_comes_before_unknown_item(tracker):
    assert set_priority(tracker, 7, 9) == refused("bad_value")


def test_set_priority_works_on_done_item(tracker):
    create(tracker)
    on_item(tracker, "close")
    assert set_priority(tracker, 1, 2) == {"ok": True, "before": 3}


@pytest.fixture
def prioritized(one_of_each):
    """one_of_each with the priorities 2, 3, 5, 5."""
    for number, priority in ((1, 2), (3, 5), (4, 5)):
        set_priority(one_of_each, number, priority)
    return one_of_each


@pytest.mark.parametrize("fields, expected", [
    ({}, [3, 4, 2, 1]),
    ({"state": "open"}, [4, 2]),
    ({"first": 2}, [3, 4]),
    ({"state": "open", "first": 1}, [4]),
])
def test_list_is_sorted_by_priority_then_number(prioritized, fields, expected):
    assert numbers(prioritized, **fields) == expected


@pytest.mark.parametrize("part, whole, expected", [
    (0, 4, 0), (1, 3, 33), (2, 3, 66), (199, 200, 99), (3, 3, 100),
    (0, 0, 100)])
def test_percentage(part, whole, expected):
    assert percentage(part, whole) == expected


def journal(tracker, number=1, **fields):
    command = {"do": "journal", "item": number, **fields}
    return tracker.answer(command)


def entry(field, old, new, by=None):
    return {"field": field, "from": old, "to": new, "by": by}


def test_creating_writes_nothing(tracker):
    create(tracker)
    assert journal(tracker) == {"ok": True, "entries": []}


def test_journal_begins_with_the_last_command(tracker):
    create(tracker)
    on_item(tracker, "start")
    set_priority(tracker, 1, 1)
    on_item(tracker, "close")
    on_item(tracker, "reopen")
    assert journal(tracker)["entries"] == [
        entry("state", "done", "open"),
        entry("state", "doing", "done"),
        entry("priority", 3, 1),
        entry("state", "open", "doing")]


def test_each_item_has_its_own_journal(tracker):
    create(tracker)
    create(tracker)
    on_item(tracker, "start", 2)
    assert journal(tracker, 1)["entries"] == []
    assert journal(tracker, 2)["entries"] == [entry("state", "open", "doing")]


@pytest.mark.parametrize("command", [
    {"do": "set_priority", "item": 1, "priority": 3},
    {"do": "set_priority", "item": 1, "priority": 9},
    {"do": "reopen", "item": 1},
    {"do": "show", "item": 1},
    {"do": "journal", "item": 1},
])
def test_no_entry_without_a_change(tracker, command):
    create(tracker)
    tracker.answer(command)
    assert journal(tracker)["entries"] == []


def test_journal_first(tracker):
    create(tracker)
    on_item(tracker, "start")
    on_item(tracker, "close")
    assert journal(tracker, first=1)["entries"] == [
        entry("state", "doing", "done")]


def test_bad_first_comes_before_unknown_item(tracker):
    assert journal(tracker, 7, first=0) == refused("bad_value")


def test_changing_an_answer_leaves_the_journal(tracker):
    create(tracker)
    on_item(tracker, "start")
    journal(tracker)["entries"].clear()
    assert len(journal(tracker)["entries"]) == 1


def test_several_changes_of_one_command_are_sorted_by_field(tracker):
    """No command changes several fields yet, so one is put in here."""
    def change_all(command):
        item = tracker._find(command["item"])
        item.title, item.state, item.priority = "B", "done", 1
        return {}

    tracker._commands["change_all"] = change_all
    create(tracker, "A")
    on_item(tracker, "change_all")
    assert journal(tracker)["entries"] == [
        entry("priority", 3, 1),
        entry("state", "open", "done"),
        entry("title", "A", "B")]


def edit(tracker, title, number=1):
    return tracker.answer({"do": "edit", "item": number, "title": title})


def add_label(tracker, label, number=1):
    command = {"do": "add_label", "item": number, "label": label}
    return tracker.answer(command)


def remove_label(tracker, label, number=1):
    command = {"do": "remove_label", "item": number, "label": label}
    return tracker.answer(command)


def labels(tracker):
    return on_item(tracker, "show")["labels"]


def test_edit_changes_the_title_trimmed(tracker):
    create(tracker)
    assert edit(tracker, " \t Paint both doors \n") == {"ok": True}
    assert on_item(tracker, "show")["title"] == "Paint both doors"
    assert journal(tracker)["entries"] == [
        entry("title", "Paint the door", "Paint both doors")]


def test_edit_works_on_done_item(tracker):
    create(tracker)
    on_item(tracker, "close")
    assert edit(tracker, "B") == {"ok": True}


@pytest.mark.parametrize("title", ["", "   ", "\t\n"])
def test_edit_with_empty_title_is_refused(tracker, title):
    create(tracker)
    assert edit(tracker, title) == refused("bad_value")
    assert on_item(tracker, "show")["title"] == "Paint the door"


def test_labels_are_in_alphabetical_order(tracker):
    create(tracker)
    for label in ("paint", "outside", "urgent"):
        assert add_label(tracker, label) == {"ok": True}
    assert labels(tracker) == ["outside", "paint", "urgent"]
    assert remove_label(tracker, "paint") == {"ok": True}
    assert labels(tracker) == ["outside", "urgent"]


def test_label_is_trimmed_and_lower_cased(tracker):
    create(tracker)
    add_label(tracker, " \t Outside \n")
    assert labels(tracker) == ["outside"]
    remove_label(tracker, " OUTSIDE ")
    assert labels(tracker) == []


@pytest.mark.parametrize("change, label", [
    (add_label, "Outside"), (remove_label, "inside")])
def test_label_command_without_effect_is_accepted(tracker, change, label):
    create(tracker)
    add_label(tracker, "outside")
    assert change(tracker, label) == {"ok": True}
    assert labels(tracker) == ["outside"]
    assert len(journal(tracker)["entries"]) == 1


@pytest.mark.parametrize("change", [add_label, remove_label])
@pytest.mark.parametrize("label", ["", "  \t\n"])
def test_empty_label_is_refused(tracker, change, label):
    create(tracker)
    assert change(tracker, label) == refused("bad_value")
    assert labels(tracker) == []


@pytest.mark.parametrize("change", [edit, add_label, remove_label])
def test_new_commands_check_value_before_item(tracker, change):
    assert change(tracker, "x", number=7) == refused("unknown_item")
    assert change(tracker, " ", number=7) == refused("bad_value")


def test_label_changes_are_journaled(tracker):
    create(tracker)
    add_label(tracker, "outside")
    remove_label(tracker, "outside")
    assert journal(tracker)["entries"] == [
        entry("labels", ["outside"], []),
        entry("labels", [], ["outside"])]


def test_changing_answered_labels_changes_nothing(tracker):
    create(tracker)
    add_label(tracker, "outside")
    labels(tracker).clear()
    journal(tracker)["entries"][0]["to"].clear()
    assert labels(tracker) == ["outside"]
    assert journal(tracker)["entries"][0]["to"] == ["outside"]


def add_user(tracker, user="ann"):
    return tracker.answer({"do": "add_user", "user": user})


def assign(tracker, user, number=1):
    command = {"do": "assign", "item": number, "user": user}
    return tracker.answer(command)


def assignee(tracker):
    return on_item(tracker, "show")["assignee"]


def test_add_user_refuses_a_name_in_use(tracker):
    assert add_user(tracker) == {"ok": True}
    assert add_user(tracker, "bob") == {"ok": True}
    assert add_user(tracker) == refused("exists")


def test_assign_and_unassign_are_journaled(tracker):
    create(tracker)
    add_user(tracker)
    assert assign(tracker, "ann") == {"ok": True}
    assert assignee(tracker) == "ann"
    assert assign(tracker, None) == {"ok": True}
    assert assignee(tracker) is None
    assert journal(tracker)["entries"] == [
        entry("assignee", "ann", None),
        entry("assignee", None, "ann")]


def test_assign_of_unknown_user_changes_nothing(tracker):
    create(tracker)
    add_user(tracker)
    assign(tracker, "ann")
    assert assign(tracker, "bob") == refused("unknown_user")
    assert assignee(tracker) == "ann"
    assert len(journal(tracker)["entries"]) == 1


@pytest.mark.parametrize("user", ["bob", None])
def test_unknown_item_comes_before_unknown_user(tracker, user):
    assert assign(tracker, user, number=7) == refused("unknown_item")


@pytest.mark.parametrize("user", [1, True, ["ann"], {}])
def test_user_that_is_no_text_is_refused(tracker, user):
    assert add_user(tracker, user) == refused("bad_value")
    assert assign(tracker, user, number=7) == refused("bad_value")


def test_null_is_not_a_name_for_a_new_user(tracker):
    assert add_user(tracker, None) == refused("bad_value")


def block(tracker, number, by, do="block"):
    return tracker.answer({"do": do, "item": number, "blocker": by})


def unblock(tracker, number, by):
    return block(tracker, number, by, do="unblock")


def blocked_by(tracker, number=1):
    return on_item(tracker, "show", number)["blocked_by"]


@pytest.fixture
def three(tracker):
    """Three open items."""
    for title in "ABC":
        create(tracker, title)
    return tracker


def test_blockers_are_listed_smallest_first_and_journaled(three):
    assert block(three, 1, 3) == {"ok": True}
    assert block(three, 1, 2) == {"ok": True}
    assert blocked_by(three) == [2, 3]
    assert unblock(three, 1, 3) == {"ok": True}
    assert blocked_by(three) == [2]
    assert journal(three)["entries"] == [
        entry("blocked_by", [2, 3], [2]),
        entry("blocked_by", [3], [2, 3]),
        entry("blocked_by", [], [3])]


@pytest.mark.parametrize("change, by", [(block, 2), (unblock, 3)])
def test_block_command_without_effect_is_accepted(three, change, by):
    block(three, 1, 2)
    assert change(three, 1, by) == {"ok": True}
    assert blocked_by(three) == [2]
    assert len(journal(three)["entries"]) == 1


@pytest.mark.parametrize("change", [block, unblock])
@pytest.mark.parametrize("number, by", [(1, 7), (7, 1), (7, 7)])
def test_block_commands_with_unknown_item(three, change, number, by):
    assert change(three, number, by) == refused("unknown_item")


def test_done_item_gets_no_new_blocker(three):
    block(three, 1, 2)
    on_item(three, "close", 2)
    on_item(three, "close", 1)
    assert block(three, 1, 3) == refused("wrong_state")
    assert block(three, 1, 1) == refused("wrong_state")
    assert block(three, 1, 2) == {"ok": True}
    assert unblock(three, 1, 2) == {"ok": True}
    assert blocked_by(three) == []


@pytest.mark.parametrize("number, by", [(1, 1), (2, 1), (3, 1)])
def test_cycle_is_refused(three, number, by):
    block(three, 1, 2)
    block(three, 2, 3)
    before = blocked_by(three, number)
    assert block(three, number, by) == refused("cycle")
    assert blocked_by(three, number) == before


def test_cycle_over_done_items_is_refused(three):
    block(three, 2, 1)
    on_item(three, "close", 1)
    on_item(three, "close", 2)
    on_item(three, "reopen", 1)
    assert block(three, 1, 2) == refused("cycle")


def test_two_ways_to_the_same_item_are_no_cycle(three):
    block(three, 1, 2)
    block(three, 2, 3)
    assert block(three, 1, 3) == {"ok": True}


def test_long_chain(tracker):
    for _ in range(1100):
        create(tracker)
    for number in range(1, 1100):  # as commands this would take very long
        tracker._items[number].blocked_by = [number + 1]
    assert block(tracker, 1100, 1) == refused("cycle")


@pytest.mark.parametrize("blocker_step", [None, "start"])
def test_waiting_item_can_be_started_but_not_closed(three, blocker_step):
    block(three, 1, 2)
    if blocker_step:
        on_item(three, blocker_step, 2)
    assert on_item(three, "start") == {"ok": True}
    assert on_item(three, "close") == refused("blocked")
    assert state(three, 1) == "doing"


@pytest.mark.parametrize("blocker_step", [None, "start"])
def test_blocked_item_stays_as_it_is(three, blocker_step):
    block(three, 1, 2)
    if blocker_step:
        on_item(three, blocker_step, 2)
    assert on_item(three, "close") == refused("blocked")
    assert on_item(three, "show")["state"] == "open"
    assert len(journal(three)["entries"]) == 1


@pytest.mark.parametrize("release", [
    lambda tracker: on_item(tracker, "close", 2),
    lambda tracker: unblock(tracker, 1, 2)])
def test_item_can_move_when_it_waits_no_longer(three, release):
    block(three, 1, 2)
    release(three)
    assert on_item(three, "start") == {"ok": True}
    assert on_item(three, "close") == {"ok": True}


def test_all_blockers_have_to_be_done(three):
    block(three, 1, 2)
    block(three, 1, 3)
    on_item(three, "close", 2)
    assert on_item(three, "close") == refused("blocked")


def test_started_item_that_gets_blocked_cannot_be_closed(three):
    on_item(three, "start")
    block(three, 1, 2)
    assert on_item(three, "close") == refused("blocked")
    assert on_item(three, "start") == refused("wrong_state")


def test_blocked_item_takes_other_changes_and_can_be_reopened(three):
    block(three, 1, 2)
    on_item(three, "close", 2)
    on_item(three, "close", 1)
    on_item(three, "reopen", 2)
    assert edit(three, "D") == {"ok": True}
    assert on_item(three, "reopen") == {"ok": True}


def test_later_commands_cannot_close_a_blocked_item(three):
    """Stands for commands added later, one of which also adds a user."""
    def force(command):
        three._users["ann"] = User()
        three._find(command["item"]).state = "done"
        return {}

    three._commands["force"] = force
    three._commands["set_state"] = three._setter("state", lambda value: True)
    block(three, 1, 2)
    set_state = {"do": "set_state", "item": 1, "state": "done"}
    assert three.answer(set_state) == refused("blocked")
    assert on_item(three, "force") == refused("blocked")
    assert on_item(three, "show")["state"] == "open"
    assert len(journal(three)["entries"]) == 1
    assert add_user(three) == {"ok": True}


def set_parent(tracker, number, parent):
    command = {"do": "set_parent", "item": number, "parent": parent}
    return tracker.answer(command)


def create_part(tracker, parent):
    command = {"do": "create", "title": "Part", "parent": parent}
    return tracker.answer(command)


def state(tracker, number):
    return on_item(tracker, "show", number)["state"]


def states(tracker):
    return [entry["state"] for entry in sorted(
        listed(tracker), key=lambda entry: entry["item"])]


@pytest.fixture
def nested(three):
    """Item 3 is a part of item 2, which is a part of item 1; all are done."""
    set_parent(three, 2, 1)
    set_parent(three, 3, 2)
    for number in (3, 2, 1):
        on_item(three, "close", number)
    return three


def test_set_parent_answers_before_and_is_journaled(three):
    assert set_parent(three, 2, 1) == {"ok": True, "before": None}
    assert set_parent(three, 2, 3) == {"ok": True, "before": 1}
    assert set_parent(three, 2, None) == {"ok": True, "before": 3}
    assert on_item(three, "show", 2)["parent"] is None
    assert journal(three, 2)["entries"] == [
        entry("parent", 3, None),
        entry("parent", 1, 3),
        entry("parent", None, 1)]


def test_create_with_parent(three):
    assert create_part(three, 2) == {"ok": True, "item": 4}
    assert on_item(three, "show", 4)["parent"] == 2
    assert create_part(three, None) == {"ok": True, "item": 5}
    assert on_item(three, "show", 5)["parent"] is None


@pytest.mark.parametrize("parent, code", [
    ("1", "bad_value"), (True, "bad_value"), (1.0, "bad_value"),
    ([1], "bad_value"), (0, "unknown_item"), (4, "unknown_item")])
def test_bad_parent_changes_nothing(three, parent, code):
    assert set_parent(three, 1, parent) == refused(code)
    assert create_part(three, parent) == refused(code)
    assert on_item(three, "show")["parent"] is None
    assert numbers(three) == [1, 2, 3]


@pytest.mark.parametrize("parent", [None, 1])
def test_set_parent_of_unknown_item(three, parent):
    assert set_parent(three, 7, parent) == refused("unknown_item")


@pytest.mark.parametrize("number, parent", [(1, 1), (1, 2), (1, 3), (2, 3)])
def test_item_cannot_be_a_part_of_itself(nested, number, parent):
    assert set_parent(nested, number, parent) == refused("cycle")
    assert states(nested) == ["done", "done", "done"]


@pytest.mark.parametrize("part_step", [None, "start"])
def test_item_with_open_part_cannot_be_closed(three, part_step):
    set_parent(three, 2, 1)
    if part_step:
        on_item(three, part_step, 2)
    assert on_item(three, "start") == {"ok": True}
    assert on_item(three, "close") == refused("open_parts")
    assert state(three, 1) == "doing"
    on_item(three, "close", 2)
    assert on_item(three, "close") == {"ok": True}


def test_blocked_comes_before_open_parts(three):
    set_parent(three, 2, 1)
    block(three, 1, 3)
    assert on_item(three, "close") == refused("blocked")


def test_reopening_a_part_reopens_all_above(nested):
    assert on_item(nested, "reopen", 3) == {"ok": True}
    assert states(nested) == ["open", "open", "open"]
    assert journal(nested, 1)["entries"][0] == entry("state", "done", "open")


@pytest.mark.parametrize("add_part", [
    lambda tracker: create_part(tracker, 3),
    lambda tracker: (create(tracker), set_parent(tracker, 4, 3))])
def test_new_open_part_reopens_all_above(nested, add_part):
    add_part(nested)
    assert states(nested) == ["open", "open", "open", "open"]


def test_done_part_reopens_nothing(three):
    on_item(three, "close", 1)
    on_item(three, "close", 2)
    set_parent(three, 2, 1)
    assert state(three, 1) == "done"


def test_doing_item_above_stays_doing(nested):
    on_item(nested, "reopen", 1)
    on_item(nested, "start", 1)
    on_item(nested, "reopen", 3)
    assert states(nested) == ["doing", "open", "open"]


def force(tracker, **changes):
    """Stands for a command added later that sets states as it likes."""
    def handler(command):
        for name, new in changes.items():
            tracker._find(int(name[1:])).state = new
        return {}

    tracker._commands["force"] = handler
    return tracker.answer({"do": "force"})


def test_later_command_reopens_all_above(nested):
    assert force(nested, i3="doing") == {"ok": True}
    assert states(nested) == ["open", "open", "doing"]


def test_later_command_cannot_close_over_open_parts(three):
    set_parent(three, 2, 1)
    assert force(three, i1="done", i3="done") == refused("open_parts")
    assert states(three) == ["open", "open", "open"]
    assert force(three, i1="done", i2="done") == {"ok": True}


def test_later_command_is_blocked_by_an_item_it_reopens(nested):
    """Item 4 waits for item 1, which the same command makes open again."""
    create(nested)
    block(nested, 4, 1)
    assert force(nested, i3="open", i4="done") == refused("blocked")
    assert states(nested) == ["done", "done", "done", "open"]
