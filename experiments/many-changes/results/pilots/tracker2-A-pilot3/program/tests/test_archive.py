import pytest
from test_items import entry, refused

from tracker import Tracker


def run(tracker, do, item=1, **fields):
    return tracker.answer({"do": do, "item": item, **fields})


def show(tracker, number=1):
    return run(tracker, "show", number)


def everything(tracker):
    """All that can be seen of the items, to tell that nothing changed."""
    return [(show(tracker, number), run(tracker, "journal", number))
            for number in range(1, 6)]


@pytest.fixture
def tracker():
    """Item 1 is archived; its part 2 and part 3 of that are done.

    Item 4 waits for item 1; item 5 is open and free.
    """
    tracker = Tracker()
    for command in [
            {"do": "create", "title": "A"},
            {"do": "create", "title": "B", "parent": 1},
            {"do": "create", "title": "C", "parent": 2},
            {"do": "create", "title": "D"},
            {"do": "create", "title": "E"},
            {"do": "add_user", "user": "ann"},
            {"do": "block", "item": 4, "blocker": 1},
            {"do": "close", "item": 3},
            {"do": "close", "item": 2},
            {"do": "close", "item": 1},
            {"do": "archive", "item": 1}]:
        assert tracker.answer(command)["ok"]
    return tracker


def test_archive_and_unarchive_are_shown_and_journaled(tracker):
    assert show(tracker)["archived"] is True
    assert run(tracker, "unarchive") == {"ok": True}
    assert show(tracker)["archived"] is False
    assert run(tracker, "journal")["entries"][:2] == [
        entry("archived", True, False), entry("archived", False, True)]


@pytest.mark.parametrize("do, number", [("archive", 5), ("unarchive", 5),
                                        ("unarchive", 2)])
def test_wrong_state(tracker, do, number):
    assert run(tracker, do, number) == refused("wrong_state")


def test_doing_item_cannot_be_archived(tracker):
    run(tracker, "start", 5)
    assert run(tracker, "archive", 5) == refused("wrong_state")


@pytest.mark.parametrize("do", ["archive", "unarchive"])
def test_unknown_item(tracker, do):
    assert run(tracker, do, 9) == refused("unknown_item")


@pytest.mark.parametrize("command", [
    {"do": "list"}, {"do": "search"}, {"do": "search", "text": "a"},
    {"do": "list", "state": "done"}])
def test_archived_item_is_in_no_list(tracker, command):
    items = tracker.answer(command)["items"]
    assert 1 not in [item["item"] for item in items]


def test_first_counts_without_archived_items(tracker):
    items = tracker.answer({"do": "list", "first": 1})["items"]
    assert [item["item"] for item in items] == [2]


def test_unarchived_item_is_listed_again(tracker):
    run(tracker, "unarchive")
    items = tracker.answer({"do": "list"})["items"]
    assert [item["item"] for item in items] == [1, 2, 3, 4, 5]


@pytest.mark.parametrize("command", [
    {"do": "archive", "item": 1},
    {"do": "start", "item": 1},
    {"do": "close", "item": 1},
    {"do": "reopen", "item": 1},
    {"do": "edit", "item": 1, "title": "A"},
    {"do": "set_priority", "item": 1, "priority": 3},
    {"do": "add_label", "item": 1, "label": "x"},
    {"do": "remove_label", "item": 1, "label": "x"},
    {"do": "assign", "item": 1, "user": "ann"},
    {"do": "block", "item": 1, "blocker": 5},
    {"do": "block", "item": 1, "blocker": 4},
    {"do": "block", "item": 5, "blocker": 1},
    {"do": "unblock", "item": 4, "blocker": 1},
    {"do": "unblock", "item": 1, "blocker": 5},
    {"do": "merge", "item": 1, "into": 5},
    {"do": "merge", "item": 5, "into": 1},
    {"do": "set_parent", "item": 1, "parent": None},
    {"do": "set_parent", "item": 1, "parent": 3},
    {"do": "set_parent", "item": 5, "parent": 1},
    {"do": "create", "title": "F", "parent": 1},
    # These would reopen item 1 over its parts.
    {"do": "reopen", "item": 2},
    {"do": "reopen", "item": 3},
    {"do": "set_parent", "item": 5, "parent": 2},
    {"do": "set_parent", "item": 5, "parent": 3},
    {"do": "create", "title": "F", "parent": 3},
])
def test_refused_as_archived_and_changes_nothing(tracker, command):
    before = everything(tracker)
    assert tracker.answer(command) == refused("archived")
    assert everything(tracker) == before
    assert tracker.answer({"do": "create", "title": "F"})["item"] == 6


@pytest.mark.parametrize("command, code", [
    ({"do": "edit", "item": 1, "title": " "}, "bad_value"),
    ({"do": "block", "item": 1, "blocker": 9}, "unknown_item"),
    ({"do": "assign", "item": 1, "user": "bob"}, "unknown_user"),
])
def test_earlier_codes_come_before_archived(tracker, command, code):
    assert tracker.answer(command) == refused(code)


def test_refusal_does_not_stick_to_the_next_command(tracker):
    run(tracker, "start")
    assert run(tracker, "reopen", 5) == refused("wrong_state")


def test_archived_item_counts_as_done(tracker):
    assert run(tracker, "start", 4) == {"ok": True}
    assert run(tracker, "close", 4) == {"ok": True}


def test_part_of_archived_item_takes_other_changes(tracker):
    assert run(tracker, "edit", 2, title="G") == {"ok": True}
    assert run(tracker, "set_parent", 2, parent=None)["ok"]
    assert run(tracker, "reopen", 2) == {"ok": True}


@pytest.mark.parametrize("number, code", [(1, "archived"), (5, "open_parts")])
def test_later_commands_cannot_change_an_archived_item(tracker, number, code):
    """Stands for a command added later that does not name what it changes."""
    def retitle_all(command):
        for item in tracker._items.values():
            item.title = "X"
        tracker._items[number].state = "done"
        return {}

    tracker._commands["retitle_all"] = retitle_all
    run(tracker, "set_parent", 4, parent=5)
    if number == 5:
        run(tracker, "unarchive")
    assert tracker.answer({"do": "retitle_all"}) == refused(code)
    assert show(tracker)["title"] == "A"
