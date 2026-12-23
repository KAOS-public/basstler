"""Rules of the journal that no command shows yet: several fields at once, a value set back, a new field."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import recording  # noqa: E402
from items import Items, shown  # noqa: E402


def one_item():
    items = Items()
    items.add("a")
    return items


def test_several_fields_of_one_command_are_in_alphabetical_order_before_older_entries():
    def change_three(items, command):
        item = items.get(1)
        item.title, item.state, item.priority = "b", "done", 1
        return {}

    def change_one(items, command):
        items.get(1).title = "c"
        return {}

    items = one_item()
    recording.recorded(items, change_one, {})
    recording.recorded(items, change_three, {})
    assert [entry["field"] for entry in items.journal(1)] == ["priority", "state", "title", "title"]


def test_a_value_set_back_within_one_command_is_no_entry():
    def there_and_back(items, command):
        items.get(1).state = "done"
        items.get(1).state = "open"
        return {}

    items = one_item()
    recording.recorded(items, there_and_back, {})
    assert items.journal(1) == []


def test_a_field_that_show_gains_is_journalled(monkeypatch):
    def with_count(item):
        return {**shown(item), "letters": len(item.title)}

    def rename(items, command):
        items.get(1).title = "abc"
        return {}

    monkeypatch.setattr(recording, "shown", with_count)
    items = one_item()
    recording.recorded(items, rename, {})
    assert items.journal(1) == [{"field": "letters", "from": 1, "to": 3, "by": None},
                                {"field": "title", "from": "a", "to": "abc", "by": None}]


def test_any_command_that_opens_a_part_reopens_everything_above_and_journals_it():
    def open_the_lowest(items, command):
        items.get(3).state = "open"
        return {}

    items = one_item()
    items.add("b")
    items.add("c")
    items.get(2).parent, items.get(3).parent = 1, 2
    for item in items.in_use():
        item.state = "done"
    recording.recorded(items, open_the_lowest, {})
    assert [item.state for item in items.in_use()] == ["open"] * 3
    assert items.journal(1) == [{"field": "state", "from": "done", "to": "open", "by": None}]
