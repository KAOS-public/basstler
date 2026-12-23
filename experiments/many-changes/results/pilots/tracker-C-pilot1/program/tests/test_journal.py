"""What no command does yet, so no statement can show it: one command that changes several fields."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import commands  # noqa: E402
from items import Items  # noqa: E402


def rewrite(items, command):
    item = items.get(command["item"])
    item.title = "new"
    item.priority = 1
    item.state = "done"
    item.state = "open"
    return {}


def test_one_command_writes_its_entries_in_the_order_of_the_field_names(monkeypatch):
    monkeypatch.setitem(commands.COMMANDS, "rewrite", rewrite)
    items = Items()
    commands.execute(items, {"do": "create", "title": "old"})
    commands.execute(items, {"do": "rewrite", "item": 1})
    assert commands.execute(items, {"do": "journal", "item": 1})["entries"] == [
        {"field": "priority", "from": 3, "to": 1, "by": None},
        {"field": "title", "from": "old", "to": "new", "by": None},
    ]
