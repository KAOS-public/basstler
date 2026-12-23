import pytest

from errors import Refused
from items import DONE, Items, listing
from test_items import OK, entry, journal, refused, send  # noqa: F401


def show(send, number):
    return send("show", item=number)


def numbers(answer):
    return [item["item"] for item in answer["items"]]


@pytest.fixture
def archived(send):
    """Item 1 is archived; item 2 is open and has nothing to do with it."""
    send("add_user", user="ann")
    send("create", title="Old door")
    send("create", title="New door")
    send("close", item=1)
    assert send("archive", item=1) == OK
    return send


@pytest.fixture
def house(send):
    """1 is archived and has the done part 2, which has the done part 3."""
    send("create", title="House")
    send("create", title="Roof", parent=1)
    send("create", title="Tile", parent=2)
    send("create", title="Loose")
    for number in (3, 2, 1):
        send("close", item=number)
    assert send("archive", item=1) == OK
    return send


def test_archive_and_unarchive(archived):
    assert show(archived, 1)["archived"] is True
    assert show(archived, 2)["archived"] is False
    assert archived("unarchive", item=1) == OK
    assert show(archived, 1)["archived"] is False
    assert numbers(archived("list")) == [1, 2]
    assert journal(archived)[:2] == [
        entry("archived", True, False), entry("archived", False, True)]


@pytest.mark.parametrize("do, fields", [
    ("list", {}),
    ("list", {"state": "done"}),
    ("search", {}),
    ("search", {"text": "old"}),
])
def test_archived_item_is_in_no_list(archived, do, fields):
    assert 1 not in numbers(archived(do, **fields))


def test_show_and_journal_still_give_it(archived):
    assert show(archived, 1)["title"] == "Old door"
    assert archived("journal", item=1)["ok"]


@pytest.mark.parametrize("do, fields", [
    ("start", {"item": 1}),
    ("close", {"item": 1}),
    ("reopen", {"item": 1}),
    ("archive", {"item": 1}),
    ("set_priority", {"item": 1, "priority": 3}),
    ("edit", {"item": 1, "title": "Old door"}),
    ("add_label", {"item": 1, "label": "x"}),
    ("remove_label", {"item": 1, "label": "x"}),
    ("assign", {"item": 1, "user": "ann"}),
    ("assign", {"item": 1, "user": None}),
    ("block", {"item": 1, "blocker": 2}),
    ("block", {"item": 2, "blocker": 1}),
    ("block", {"item": 1, "blocker": 1}),
    ("unblock", {"item": 1, "blocker": 2}),
    ("unblock", {"item": 2, "blocker": 1}),
    ("set_parent", {"item": 1, "parent": None}),
    ("set_parent", {"item": 1, "parent": 2}),
    ("set_parent", {"item": 2, "parent": 1}),
    ("set_parent", {"item": 1, "parent": 1}),
    ("create", {"title": "Part", "parent": 1}),
])
def test_commands_naming_it_are_refused(archived, do, fields):
    before = [show(archived, 1), show(archived, 2), journal(archived)]
    assert archived(do, **fields) == refused("archived")
    assert [show(archived, 1), show(archived, 2), journal(archived)] == before
    assert archived("create", title="Next") == {**OK, "item": 3}


@pytest.mark.parametrize("do, fields, code", [
    ("set_priority", {"item": 1, "priority": 9}, "bad_value"),
    ("assign", {"item": 1, "user": "bob"}, "unknown_user"),
    ("block", {"item": 1, "blocker": 9}, "unknown_item"),
    ("set_parent", {"item": 1, "parent": 9}, "unknown_item"),
])
def test_errors_that_come_first(archived, do, fields, code):
    assert archived(do, **fields) == refused(code)


@pytest.mark.parametrize("do, code", [
    ("archive", "wrong_state"), ("unarchive", "wrong_state")])
def test_wrong_state(send, do, code):
    send("create", title="Door")
    assert send(do, item=1) == refused(code)
    send("start", item=1)
    assert send(do, item=1) == refused(code)
    assert send(do, item=9) == refused("unknown_item")


@pytest.mark.parametrize("do, fields", [
    ("reopen", {"item": 2}),
    ("reopen", {"item": 3}),
    ("create", {"title": "New", "parent": 2}),
    ("create", {"title": "New", "parent": 3}),
    ("set_parent", {"item": 4, "parent": 3}),
])
def test_nothing_reopens_an_archived_item_from_below(house, do, fields):
    before = [show(house, number) for number in (1, 2, 3, 4)]
    assert house(do, **fields) == refused("archived")
    assert [show(house, number) for number in (1, 2, 3, 4)] == before
    assert house("create", title="Next") == {**OK, "item": 5}


def test_archived_comes_before_cycle(send):
    for title, parent in [("Top", None), ("Middle", 1), ("Bottom", 2)]:
        send("create", title=title, parent=parent)
    send("close", item=3)
    send("close", item=2)
    send("archive", item=2)
    assert send("set_parent", item=1, parent=3) == refused("archived")


def test_changes_that_leave_it_alone_are_allowed(house):
    assert house("edit", item=2, title="Big roof") == OK
    house("close", item=4)
    assert house("set_parent", item=4, parent=3) == {**OK, "before": None}
    assert house("set_parent", item=2, parent=None) == {**OK, "before": 1}
    assert house("reopen", item=2) == OK


def test_it_still_counts_as_done_for_waiting_items(send):
    send("create", title="Blocker")
    send("create", title="Waiting")
    send("block", item=2, blocker=1)
    send("close", item=1)
    send("archive", item=1)
    assert send("start", item=2) == OK
    assert send("close", item=2) == OK


def test_no_way_of_changing_an_archived_item():
    items = Items()
    item, other = items.add("Door"), items.add("Roof")
    item.state = DONE
    item.archive()
    with pytest.raises(Refused, match="archived"):
        item.title = "Window"
    with pytest.raises(Refused, match="archived"):
        other.parent = item.item
    assert items.all() == [other]
    assert listing([item, other]) == [other.fields()]
