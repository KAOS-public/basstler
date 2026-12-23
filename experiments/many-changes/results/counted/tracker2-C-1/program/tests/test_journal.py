from journal import Journal


def test_one_command_is_written_by_field_name_before_older_commands():
    journal = Journal()
    first = {"state": "open", "priority": 3, "title": "a"}
    second = {**first, "title": "b"}
    third = {**second, "state": "done", "priority": 1}
    journal.record({1: first}, {1: second})
    journal.record({1: second}, {1: third})
    assert [e["field"] for e in journal.entries(1)] == ["priority", "state", "title"]


def test_an_item_made_by_the_command_gets_no_entry():
    journal = Journal()
    journal.record({}, {1: {"state": "open"}})
    assert journal.entries(1) == []
