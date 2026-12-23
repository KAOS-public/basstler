"""No command changes several fields yet, so the Journal is tested itself."""

from journal import Journal


def test_one_command_is_alphabetical_and_stands_before_earlier_ones():
    journal = Journal()
    first = {1: {"title": "a", "state": "open", "priority": 3}}
    second = {1: {"title": "a", "state": "doing", "priority": 3}}
    third = {1: {"title": "b", "state": "done", "priority": 3}}
    journal.record(first, second, None)
    journal.record(second, third, "ann")
    assert journal.entries(1) == [
        {"field": "state", "from": "doing", "to": "done", "by": "ann"},
        {"field": "title", "from": "a", "to": "b", "by": "ann"},
        {"field": "state", "from": "open", "to": "doing", "by": None},
    ]


def test_a_new_item_gets_no_entries():
    journal = Journal()
    journal.record({}, {1: {"state": "open"}}, None)
    assert journal.entries(1) == []
