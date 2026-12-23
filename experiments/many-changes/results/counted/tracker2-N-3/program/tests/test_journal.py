import pytest

import commands
from commands import execute
from items import Items


@pytest.fixture
def run():
    items = Items()
    return lambda do, **fields: execute(items, {"do": do, **fields})


def entry(field, old, new):
    return {"field": field, "from": old, "to": new, "by": None}


def journal(run, number=1, **fields):
    answer = run("journal", item=number, **fields)
    assert answer["ok"]
    return answer["entries"]


def test_creating_writes_nothing(run):
    run("create", title="a")
    assert run("journal", item=1) == {"ok": True, "entries": []}


def test_entries_begin_with_the_last_command(run):
    run("create", title="a")
    run("start", item=1)
    run("set_priority", item=1, priority=1)
    run("close", item=1)
    run("reopen", item=1)
    assert journal(run) == [
        entry("state", "done", "open"),
        entry("state", "doing", "done"),
        entry("priority", 3, 1),
        entry("state", "open", "doing")]


def test_each_item_has_its_own_journal(run):
    run("create", title="a")
    run("create", title="b")
    run("start", item=2)
    assert journal(run, 1) == []
    assert journal(run, 2) == [entry("state", "open", "doing")]


def test_same_value_and_refused_commands_write_nothing(run):
    run("create", title="a")
    run("set_priority", item=1, priority=3)
    run("reopen", item=1)
    run("set_priority", item=1, priority=9)
    run("show", item=1)
    run("list")
    assert journal(run) == []


@pytest.fixture
def change_all(monkeypatch):
    """A made-up command that changes several fields of every item."""
    def handler(items, command):
        for item in items.all():
            item.title, item.state = "z", "done"
            item.priority, old = 1, item.priority
            item.priority = old
        return {}

    monkeypatch.setitem(commands.HANDLERS, "change_all", handler)


def test_any_command_is_journalled_by_field_name(run, change_all):
    run("create", title="a")
    run("create", title="b")
    run("set_priority", item=2, priority=2)
    run("change_all")
    assert journal(run, 1) == [
        entry("state", "open", "done"), entry("title", "a", "z")]
    assert journal(run, 2) == [
        entry("state", "open", "done"), entry("title", "b", "z"),
        entry("priority", 3, 2)]


@pytest.mark.parametrize("first, count", [(1, 1), (2.0, 2), (9, 2)])
def test_first_entries(run, first, count):
    run("create", title="a")
    run("start", item=1)
    run("close", item=1)
    newest_first = [
        entry("state", "doing", "done"), entry("state", "open", "doing")]
    assert journal(run, first=first) == newest_first[:count]


@pytest.mark.parametrize("fields, code", [
    ({"item": 1}, "unknown_item"),
    ({"item": 1, "first": 0}, "bad_value"),
    ({"item": 1, "first": 1.5}, "bad_value")])
def test_journal_refusals(run, fields, code):
    assert run("journal", **fields) == {"ok": False, "error": code}
