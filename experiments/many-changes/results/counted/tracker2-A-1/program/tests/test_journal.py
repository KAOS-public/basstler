from journal import Journal


def test_fields_changed_together_stand_in_alphabetical_order():
    journal = Journal()
    journal.record(
        {1: {"title": "A", "state": "open", "priority": 3}},
        {1: {"title": "B", "state": "open", "priority": 1}},
    )
    journal.record(
        {1: {"title": "B", "state": "open", "priority": 1}},
        {1: {"title": "B", "state": "done", "priority": 2}},
    )
    assert [entry["field"] for entry in journal.entries(1)] == [
        "priority", "state", "priority", "title",
    ]


def test_new_items_get_no_entry():
    journal = Journal()
    journal.record({}, {1: {"state": "open"}})
    assert journal.entries(1) == []
