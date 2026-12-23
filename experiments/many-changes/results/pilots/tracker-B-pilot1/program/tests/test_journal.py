import pytest

from commands import COMMANDS


def entry(field, old, new):
    return {"field": field, "from": old, "to": new, "by": None}


def journal(run, number=1):
    answer = run("journal", item=number)
    assert answer["ok"]
    return answer["entries"]


def test_creating_writes_nothing(run):
    run("create", title="a")
    assert run("journal", item=1) == {"ok": True, "entries": []}


def test_changes_are_listed_oldest_first(run):
    run("create", title="a")
    run("start", item=1)
    run("set_priority", item=1, priority=1)
    run("close", item=1)
    run("reopen", item=1)
    assert journal(run) == [
        entry("state", "open", "doing"),
        entry("priority", 3, 1),
        entry("state", "doing", "done"),
        entry("state", "done", "open"),
    ]


def test_each_item_has_its_own_journal(run):
    run("create", title="a")
    run("create", title="b")
    run("start", item=2)
    assert journal(run, 1) == []
    assert journal(run, 2) == [entry("state", "open", "doing")]


@pytest.mark.parametrize("do, fields", [
    ("set_priority", {"priority": 3}),
    ("set_priority", {"priority": 3.0}),
    ("set_priority", {"priority": 9}),
    ("reopen", {}),
    ("show", {}),
    ("journal", {}),
])
def test_no_entry_without_a_change(run, do, fields):
    run("create", title="a")
    run(do, item=1, **fields)
    assert journal(run) == []


@pytest.mark.parametrize("number", [0, -1, 2])
def test_journal_of_an_unknown_item(run, number):
    run("create", title="a")
    assert run("journal", item=number) == {"ok": False,
                                           "error": "unknown_item"}


def test_later_command_is_journaled_by_field_name(run, monkeypatch):
    def change_all(store, command):
        item = store.get(command["item"])
        item.title, item.state, item.priority = "b", "done", 1
        return {}

    monkeypatch.setitem(COMMANDS, "change_all", change_all)
    run("create", title="a")
    run("change_all", item=1)
    assert journal(run) == [
        entry("priority", 3, 1),
        entry("state", "open", "done"),
        entry("title", "a", "b"),
    ]


def test_value_changed_and_changed_back_gets_no_entry(run, monkeypatch):
    def there_and_back(store, command):
        item = store.get(command["item"])
        item.state = "done"
        item.state = "open"
        return {}

    monkeypatch.setitem(COMMANDS, "there_and_back", there_and_back)
    run("create", title="a")
    run("there_and_back", item=1)
    assert journal(run) == []
