"""The order of entries, tested on the journal itself."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from journal import Journal  # noqa: E402


def test_one_command_writes_its_fields_in_alphabetical_order():
    journal = Journal()
    journal.record(
        {1: {"state": "open", "priority": 3, "title": "Door"}},
        {1: {"state": "done", "priority": 1, "title": "Door"}},
    )
    journal.record({1: {"state": "done"}}, {1: {"state": "open"}})
    assert [entry["field"] for entry in journal.entries(1)] == [
        "state", "priority", "state"]
    assert journal.entries(1)[0]["to"] == "open"


def test_new_item_gets_no_entry():
    journal = Journal()
    journal.record({}, {1: {"state": "open"}})
    assert journal.entries(1) == []
