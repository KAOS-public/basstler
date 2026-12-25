"""Calls that are refused while they are being carried out.

Every command that changes something is recorded in the history, so one that is
not and yet refuses an entry after having changed something is made up here.
"""
import pytest

import commands
from lists import each_line
from store import Store


def take_each(store, request):
    each_line([2, 2], lambda count: store.stock.remove("tea", "shelf", count))
    return {"ok": {}}


@pytest.mark.parametrize("is_change", [True, False])
def test_refused_entry_undoes_the_earlier_ones(monkeypatch, is_change):
    command = commands.Command(take_each, {}, is_change)
    monkeypatch.setitem(commands.COMMANDS, "take-each", command)
    store = Store()
    commands.answer(store, {"do": "receive", "item": "tea", "place": "shelf",
                            "count": 3})

    assert commands.answer(store, {"do": "take-each"}) == {
        "error": "not-enough", "have": 1, "line": 2}
    assert store.stock.count_at("tea", "shelf") == 3
    assert commands.answer(store, {"do": "undo"}) == {
        "ok": {"undone": "receive"}}
    assert store.stock.count_at("tea", "shelf") == 0
