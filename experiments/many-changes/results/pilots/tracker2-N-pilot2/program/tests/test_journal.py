import pytest

from helpers import run
from journal import Journal
from tracker import Tracker


def entry(field, old, new):
    return {"field": field, "from": old, "to": new, "by": None}


def journal(tracker, item=1, **fields):
    return run(tracker, "journal", item, **fields)["entries"]


def test_creating_writes_nothing(tracker):
    assert run(tracker, "journal") == {"ok": True, "entries": []}


def test_changes_are_listed_newest_first(tracker):
    run(tracker, "start")
    run(tracker, "set_priority", priority=1)
    run(tracker, "close")
    run(tracker, "reopen")
    assert journal(tracker) == [
        entry("state", "done", "open"),
        entry("state", "doing", "done"),
        entry("priority", 3, 1),
        entry("state", "open", "doing"),
    ]


def test_same_value_and_refused_commands_write_nothing(tracker):
    run(tracker, "set_priority", priority=3)
    run(tracker, "reopen")
    run(tracker, "set_priority", priority=9)
    run(tracker, "show")
    assert journal(tracker) == []


def test_each_item_has_its_own_journal(tracker):
    tracker.handle({"do": "create", "title": "Oil hinge"})
    run(tracker, "start", 2)
    assert journal(tracker, 1) == []
    assert journal(tracker, 2) == [entry("state", "open", "doing")]


def test_first_shortens_the_journal(tracker):
    run(tracker, "start")
    run(tracker, "close")
    assert journal(tracker, first=1) == [entry("state", "doing", "done")]


@pytest.mark.parametrize("fields, code", [
    ({"item": 9}, "unknown_item"),
    ({"item": 1, "first": 0}, "bad_value"),
    ({"item": 9, "first": 1.5}, "bad_value"),
])
def test_journal_errors(tracker, fields, code):
    answer = tracker.handle({"do": "journal", **fields})
    assert answer == {"ok": False, "error": code}


def test_changing_an_answer_changes_no_entry(tracker):
    run(tracker, "start")
    journal(tracker)[0]["to"] = "changed"
    assert journal(tracker) == [entry("state", "open", "doing")]


def test_several_fields_of_one_command_stand_alphabetically():
    record = Journal()
    record.record({1: {"title": "a", "state": "open", "priority": 3}},
                  {1: {"title": "b", "state": "done", "priority": 3}}, None)
    record.record({1: {"title": "b", "priority": 3}},
                  {1: {"title": "c", "priority": 2}}, None)
    assert record.entries(1) == [
        entry("priority", 3, 2), entry("title", "b", "c"),
        entry("state", "open", "done"), entry("title", "a", "b"),
    ]
