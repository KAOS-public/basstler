"""The rules for lists that no command of the program can show yet.

A delivery cannot be refused while its entries are carried out, so these tests
add a command that can: it takes several items from one place.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import commands  # noqa: E402
from counts import read_count  # noqa: E402
from fields import for_each_entry, list_of  # noqa: E402
from names import read_name  # noqa: E402
from shop import Shop  # noqa: E402


def take_all(shop, request):
    for_each_entry(request["lines"], lambda entry: shop.stock.take(
        entry["item"], "shelf", entry["count"]))
    return {"ok": {}}


def test_a_refusal_while_carrying_out_has_its_line_and_changes_nothing(
        monkeypatch):
    lines = list_of(("item", read_name), ("count", read_count))
    monkeypatch.setitem(commands.COMMANDS, "take-all", (
        take_all, (("lines", lines),), commands.CHANGE))
    shop = Shop()
    shop.stock.receive("tea", "shelf", 3)
    shop.history.commit("receive")

    # The second entry finds what the first one left.
    entry = {"item": "tea", "count": 2}
    answered = commands.answer(
        shop, {"do": "take-all", "lines": [entry, entry]})

    assert answered == {"error": "not-enough", "have": 1, "line": 2}
    assert shop.stock.count_at("tea", "shelf") == 3
    assert commands.answer(shop, {"do": "undo"}) == {
        "ok": {"undone": "receive"}}
    assert shop.stock.count_at("tea", "shelf") == 0
