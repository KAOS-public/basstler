"""Requirement 15: many at once."""
import pytest

import commands


@pytest.fixture
def three(run):
    """Items 1 to 3 and the member ann."""
    for title in "abc":
        run("create", title=title)
    run("add_user", user="ann")
    return run


def bulk(run, numbers, do, by=None, **fields):
    sender = {} if by is None else {"by": by}
    return run("bulk", items=numbers, change={"do": do, **fields}, **sender)


def refused(code, **fields):
    return {"ok": False, "error": code, **fields}


def shown(run, name):
    return [run("show", item=number)[name] for number in (1, 2, 3)]


def entries(run, number):
    return run("journal", item=number)["entries"]


def test_changes_the_named_items(three):
    assert bulk(three, [3, 1], "set_priority", priority=1) == {"ok": True}
    assert shown(three, "priority") == [1, 3, 1]


def test_items_are_taken_in_their_order(three):
    three("set_parent", item=2, parent=1)
    assert bulk(three, [1, 2], "close") == refused("open_parts", item=1)
    assert bulk(three, [2, 1], "close") == {"ok": True}


@pytest.mark.parametrize("numbers, do, fields, code, number", [
    ([1, 9], "start", {}, "unknown_item", 9),
    ([1, 1], "start", {}, "wrong_state", 1),
    ([3, 1], "set_priority", {"priority": 9}, "bad_value", 3),
    ([1, 2], "assign", {"user": "bob"}, "unknown_user", 1),
    ([1, 2], "block", {"blocker": 2}, "cycle", 2),
    ([2, 1], "merge", {"into": 1}, "bad_value", 1)])
def test_refused_for_one_item_changes_nothing(
        three, numbers, do, fields, code, number):
    before = [three("show", item=n) for n in (1, 2, 3)]
    assert bulk(three, numbers, do, **fields) == refused(code, item=number)
    assert [three("show", item=n) for n in (1, 2, 3)] == before
    assert [entries(three, n) for n in (1, 2, 3)] == [[], [], []]


def test_rules_hold_for_each_item(three):
    three("block", item=2, blocker=3)
    assert bulk(three, [1, 2], "close") == refused("blocked", item=2)
    three("assign", item=1, user="ann")
    three("assign", item=3, user="ann")
    three("set_limit", user="ann", limit=1)
    assert bulk(three, [1, 3], "start") == refused("too_much_work", item=3)
    assert shown(three, "state") == ["open"] * 3


def test_archive_and_unarchive(three):
    bulk(three, [1, 2], "close")
    assert bulk(three, [1, 2], "archive") == {"ok": True}
    assert bulk(three, [3, 1], "start") == refused("archived", item=1)
    assert bulk(three, [2, 1], "unarchive") == {"ok": True}
    assert shown(three, "archived") == [False] * 3


def test_done_item_with_a_new_open_part_is_opened(three):
    three("close", item=1)
    assert bulk(three, [2, 3], "set_parent", parent=1) == {"ok": True}
    assert shown(three, "state") == ["open"] * 3


def test_journal_takes_the_bulk_as_one_command(three):
    bulk(three, [1, 1], "set_priority", priority=2, by="ann")
    assert entries(three, 1) == [
        {"field": "priority", "from": 3, "to": 2, "by": "ann"}]


@pytest.mark.parametrize("do", [
    "show", "journal", "list", "search", "load", "create", "add_user",
    "set_role", "set_limit", "protect", "bulk", "dance"])
def test_change_must_change_an_item(three, do):
    assert bulk(three, [1], do) == refused("bad_value")
    assert bulk(three, [], do, by="bob") == refused("bad_value")


def test_every_command_is_known_to_have_an_item_or_not():
    """A new command goes into ITEM_COMMANDS or into the list here."""
    assert set(commands.HANDLERS) - commands.ITEM_COMMANDS == {
        "create", "list", "search", "load", "add_user", "set_role",
        "set_limit", "protect", "add_sprint", "sprint",
            "close_sprint", "inbox", "remove_user", "rename_label"}


def test_later_commands_can_be_given(three, monkeypatch):
    seen = []
    monkeypatch.setitem(
        commands.HANDLERS, "later",
        lambda items, command: seen.append(command["item"]) or {})
    monkeypatch.setattr(
        commands, "ITEM_COMMANDS", commands.ITEM_COMMANDS | {"later"})
    assert bulk(three, [3, 1], "later") == {"ok": True}
    assert seen == [3, 1]


def test_no_items(three):
    assert bulk(three, [], "start") == {"ok": True}
    assert bulk(three, [], "start", by="bob") == refused("unknown_user")


def test_unknown_sender(three):
    assert bulk(three, [2, 1], "start", by="bob") == refused(
        "unknown_user", item=2)
    assert shown(three, "state") == ["open"] * 3


def test_protection(three):
    three("add_user", user="gus")
    three("set_role", user="gus", role="guest")
    three("protect", on=True)
    assert bulk(three, [1], "start") == refused("not_allowed")
    assert bulk(three, [1], "start", by="gus") == refused("not_allowed")
    assert bulk(three, [1], "start", by="ann") == {"ok": True}


def test_bad_sender_name(three):
    assert bulk(three, [1], "start", by=" ") == refused("bad_value")
