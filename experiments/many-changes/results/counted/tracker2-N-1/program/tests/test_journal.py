import pytest


def entry(field, old, new):
    return {"field": field, "from": old, "to": new, "by": None}


def entries(run, item=1, **fields):
    return run("journal", item=item, **fields)["entries"]


def test_creating_writes_nothing(run):
    run("create", title="a")
    assert run("journal", item=1) == {"ok": True, "entries": []}


def test_last_command_comes_first(run):
    run("create", title="a")
    run("start", item=1)
    run("set_priority", item=1, priority=1)
    run("close", item=1)
    run("reopen", item=1)
    assert entries(run) == [
        entry("state", "done", "open"),
        entry("state", "doing", "done"),
        entry("priority", 3, 1),
        entry("state", "open", "doing"),
    ]


def test_each_item_has_its_own_journal(run):
    run("create", title="a")
    run("create", title="b")
    run("start", item=2)
    assert entries(run, item=1) == []
    assert entries(run, item=2) == [entry("state", "open", "doing")]


def test_same_value_and_refused_commands_write_nothing(run):
    run("create", title="a")
    run("set_priority", item=1, priority=3)
    run("reopen", item=1)
    run("set_priority", item=1, priority=9)
    run("show", item=1)
    assert entries(run) == []


def test_several_fields_of_several_items(run, add_command):
    def change(item):
        item.title = "z"
        item.state = "done"
        item.priority = 1

    add_command("change_all", change)
    run("create", title="a")
    run("create", title="b")
    run("start", item=1)
    run("change_all")
    assert entries(run) == [
        entry("priority", 3, 1),
        entry("state", "doing", "done"),
        entry("title", "a", "z"),
        entry("state", "open", "doing"),
    ]
    assert entries(run, item=2) == [
        entry("priority", 3, 1),
        entry("state", "open", "done"),
        entry("title", "b", "z"),
    ]


def test_only_the_value_after_the_whole_command_counts(run, add_command):
    def change(item):
        item.priority = 1
        item.priority = 3
        item.state = "doing"
        item.state = "done"

    add_command("change_twice", change)
    run("create", title="a")
    run("change_twice")
    assert entries(run) == [entry("state", "open", "done")]


def test_first_shortens_the_journal(run):
    run("create", title="a")
    run("start", item=1)
    run("close", item=1)
    assert entries(run, first=1) == [entry("state", "doing", "done")]
    assert len(entries(run, first=9)) == 2


def test_journal_order_of_errors(run):
    assert run("journal", item=9, first=0) == {
        "ok": False, "error": "bad_value"
    }
    assert run("journal", item=9, first=1) == {
        "ok": False, "error": "unknown_item"
    }
