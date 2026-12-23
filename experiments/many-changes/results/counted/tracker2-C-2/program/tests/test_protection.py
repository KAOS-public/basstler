"""What no command shows yet: a command added later is protected without saying so."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import commands  # noqa: E402
from items import Items  # noqa: E402


def test_a_new_command_is_for_members_only_while_protection_is_on(monkeypatch):
    monkeypatch.setitem(commands.COMMANDS, "new_command", lambda items, command: {})
    items = Items()
    items.add_user("ann")
    items.add_user("gus")
    items.get_user("gus").role = "guest"
    items.protected = True
    refused = {"ok": False, "error": "not_allowed"}
    assert commands.answer(items, {"do": "new_command"}) == refused
    assert commands.answer(items, {"do": "new_command", "by": "gus"}) == refused
    assert commands.answer(items, {"do": "new_command", "by": "ann"}) == {"ok": True}
