"""Requirement 10: archive."""
import pytest

import commands

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


@pytest.fixture
def archived(run):
    """Item 1 is archived, item 2 is open."""
    run("create", title="door")
    run("create", title="door too")
    run("close", item=1)
    assert run("archive", item=1) == OK
    return run


def test_archive_and_unarchive(archived):
    assert archived("show", item=1)["archived"] is True
    assert archived("unarchive", item=1) == OK
    assert archived("show", item=1)["archived"] is False
    assert archived("journal", item=1)["entries"][:2] == [
        {"field": "archived", "from": True, "to": False, "by": None},
        {"field": "archived", "from": False, "to": True, "by": None}]
    assert len(archived("list")["items"]) == 2


@pytest.mark.parametrize("state", ["open", "doing"])
def test_only_done_items_can_be_archived(run, state):
    run("create", title="a")
    if state == "doing":
        run("start", item=1)
    assert run("archive", item=1) == refused("wrong_state")
    assert run("show", item=1)["archived"] is False


@pytest.mark.parametrize("do, item, code", [
    ("unarchive", 2, "wrong_state"),
    ("unarchive", 9, "unknown_item"),
    ("archive", 9, "unknown_item")])
def test_refusals(archived, do, item, code):
    assert archived(do, item=item) == refused(code)


@pytest.mark.parametrize("do, fields", [
    ("list", {}), ("list", {"state": "done"}),
    ("search", {"text": "door"}), ("search", {"assignee": None})])
def test_not_listed(archived, do, fields):
    numbers = [item["item"] for item in archived(do, **fields)["items"]]
    assert 1 not in numbers


@pytest.mark.parametrize("do, fields", [
    ("archive", {"item": 1}),
    ("start", {"item": 1}),
    ("close", {"item": 1}),
    ("reopen", {"item": 1}),
    ("set_priority", {"item": 1, "priority": 3}),
    ("edit", {"item": 1, "title": "door"}),
    ("add_label", {"item": 1, "label": "x"}),
    ("remove_label", {"item": 1, "label": "x"}),
    ("assign", {"item": 1, "user": None}),
    ("block", {"item": 1, "blocker": 2}),
    ("block", {"item": 2, "blocker": 1}),
    ("block", {"item": 1, "blocker": 1}),
    ("unblock", {"item": 2, "blocker": 1}),
    ("set_parent", {"item": 1, "parent": None}),
    ("set_parent", {"item": 2, "parent": 1}),
    ("set_parent", {"item": 1, "parent": 1}),
    ("create", {"title": "a", "parent": 1})])
def test_naming_an_archived_item(archived, do, fields):
    before = [archived("show", item=number) for number in (1, 2)]
    assert archived(do, **fields) == refused("archived")
    assert [archived("show", item=number) for number in (1, 2)] == before
    assert archived("show", item=3) == refused("unknown_item")


@pytest.mark.parametrize("do, fields, code", [
    ("set_priority", {"item": 1, "priority": 9}, "bad_value"),
    ("block", {"item": 1, "blocker": 9}, "unknown_item"),
    ("assign", {"item": 1, "user": "bob"}, "unknown_user")])
def test_earlier_errors_come_first(archived, do, fields, code):
    assert archived(do, **fields) == refused(code)


@pytest.fixture
def family(run):
    """Item 3 is part of item 2, part of item 1; 1 and 2 are archived."""
    run("create", title="a")
    run("create", title="b", parent=1)
    run("create", title="c", parent=2)
    for number in (3, 2, 1):
        run("close", item=number)
    run("archive", item=1)
    run("archive", item=2)
    return run


@pytest.mark.parametrize("do, fields", [
    ("reopen", {"item": 3}),
    ("set_parent", {"item": 4, "parent": 3})])
def test_archived_item_above_is_not_reopened(family, do, fields):
    family("create", title="d")
    assert family(do, **fields) == refused("archived")
    assert family("show", item=2)["state"] == "done"
    assert family("show", item=3)["state"] == "done"
    assert family("show", item=4)["parent"] is None


def test_still_counts_as_done_for_waiting_items(archived):
    archived("unarchive", item=1)
    archived("block", item=2, blocker=1)
    archived("archive", item=1)
    assert archived("close", item=2) == OK


@pytest.mark.parametrize("field, value", [("title", "z"), ("state", "open")])
def test_later_command_cannot_change_it(archived, monkeypatch, field, value):
    def change(items, command):
        setattr(items.peek(1), field, value)
        return {}

    monkeypatch.setitem(commands.HANDLERS, "later", change)
    assert archived("later") == refused("archived")
    assert archived("show", item=1)[field] != value


def test_later_command_cannot_name_it(archived, monkeypatch):
    def look(items, command):
        items.get(command["other"])
        return {}

    monkeypatch.setitem(commands.HANDLERS, "later", look)
    assert archived("later", other=1) == refused("archived")
    assert archived("later", other=2) == OK
