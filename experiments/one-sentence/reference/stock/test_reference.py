"""Checks the reference against answers read off the requirements."""

from __future__ import annotations

import random
import unittest
from typing import Any

from commands import CHANGES
from session import Session


def lines(**counts: int) -> list[dict[str, Any]]:
    """Entries of a list, by item."""
    return [{"item": item, "count": count} for item, count in counts.items()]


class ReferenceTest(unittest.TestCase):
    """One shop per test."""

    def setUp(self) -> None:
        self.start(20)

    def start(self, step: int) -> None:
        self.session = Session(step)

    def do(self, command: str, **fields: Any) -> dict[str, Any]:
        source = {"from": fields.pop("source")} if "source" in fields else {}
        return self.session.answer({"do": command, **source, **fields})

    def ok(self, expected: Any, command: str, low: Any = None, **fields: Any) -> None:
        answer = {"ok": expected} | ({"low": low} if low else {})
        self.assertEqual(self.do(command, **fields), answer)

    def no(self, code: str, details: dict[str, Any], command: str, **fields: Any) -> None:
        before = (self.session.shop, len(self.session.done), len(self.session.taken_back))
        self.assertEqual(self.do(command, **fields), {"error": code, **details})
        after = (self.session.shop, len(self.session.done), len(self.session.taken_back))
        self.assertEqual(before, after)

    def test_stock(self) -> None:
        self.ok({"count": 5}, "receive", item=" Tea ", place="SHELF", count=5)
        self.ok({"count": 3}, "take", item="tea", place="shelf", count=2)
        self.ok({"from": 2, "to": 1}, "move", item="tea", source="shelf", to="cellar", count=1)
        self.ok({"total": 3, "places": [{"place": "cellar", "count": 1}, {"place": "shelf", "count": 2}]}, "stock", item="tea")
        self.no("not-enough", {"have": 2}, "take", item="tea", place="shelf", count=3)
        self.no("same-place", {}, "move", item="tea", source="shelf", to="Shelf", count=9)
        self.no("unknown-command", {}, "dance")
        self.no("unknown-command", {}, [])
        self.ok({"count": 0}, "take", item="tea", place="cellar", count=1)
        self.ok([], "place", place="cellar")
        self.ok([{"item": "tea", "total": 2}], "items")
        self.ok({"total": 0, "places": []}, "stock", item="jam")

    def test_field_checks(self) -> None:
        for name in ["", " ", "1a", "-a", "a b", "é", "a" * 21, None, 3, "\ta"]:
            self.no("bad-name", {"field": "item"}, "receive", item=name, place="", count=0)
        self.ok({"count": 1}, "receive", item="a" * 20, place="p-1", count=1)
        for count in [0, -1, 1000001, 5.0, "5", True, None]:
            self.no("bad-count", {"field": "count"}, "take", item="a", place="b", count=count)
            self.no("bad-count", {"field": "count"}, "limit", place="b", count=count)
            self.no("bad-count", {"field": "price"}, "price", item="b", price=count)
        self.no("bad-name", {"field": "to"}, "move", item="a", source="b", to="", count=0)
        self.no("bad-count", {"field": "count"}, "minimum", item="a", count=-1)
        self.no("bad-count", {"field": "from"}, "discount", item="a", source=0, percent=101)
        self.no("bad-count", {"field": "percent"}, "discount", item="a", source=1, percent=101)
        self.no("bad-name", {"field": "place"}, "return", order=9, item="a", count=1, place="")
        self.no("unknown-order", {}, "return", order=9, item="a", count=1, place="b")
        for bad in [None, [], {}, "x"]:
            self.no("bad-list", {"field": "lines"}, "delivery", place="a", lines=bad)
            self.no("bad-list", {"field": "parts"}, "recipe", kit="a", parts=bad)
        self.no("bad-name", {"field": "item", "line": 2}, "order", customer="a", lines=[*lines(tea=1), 7])
        self.no("bad-count", {"field": "count", "line": 1}, "recipe", kit="a", parts=lines(a=0, b=1))
        self.no("bad-name", {"field": "customer"}, "order", lines=[])

    def test_limits(self) -> None:
        self.ok({"place": "s", "limit": 10}, "limit", place="s", count=10)
        self.no("place-full", {"room": 3, "line": 2}, "delivery", place="s", lines=lines(tea=7, jam=4))
        self.no("bad-count", {"field": "count", "line": 2}, "delivery", place="s", lines=lines(tea=70, jam=0))
        self.ok({"pieces": 10}, "delivery", place="s", lines=lines(tea=7, jam=3))
        self.do("limit", place="s", count=4)
        self.no("place-full", {"room": 0}, "receive", item="tea", place="s", count=1)
        self.ok({"count": 2}, "take", item="tea", place="s", count=5)
        self.ok({"undone": "take"}, "undo")
        self.ok({"redone": "take"}, "redo")
        self.do("undo")
        self.no("not-enough", {"have": 0}, "move", item="tea", source="b", to="s", count=1)
        self.ok({"moved": []}, "close-place", place="b", to="s")
        self.do("receive", item="x", place="b", count=2)
        self.no("place-full", {"room": 0}, "close-place", place="b", to="s")
        self.ok({"moved": lines(jam=3, tea=7)}, "close-place", place="s", to="b")
        self.ok({"count": 50}, "receive", item="tea", place="s", count=50)
        self.no("same-place", {}, "close-place", place="s", to="S")

    def test_orders(self) -> None:
        self.do("price", item="tea", price=33)
        self.do("discount", item="tea", source=10, percent=15)
        self.ok({"order": 1}, "order", customer="Ann", lines=[*lines(tea=5, jam=1), *lines(tea=6)])
        self.do("price", item="tea", price=99)
        shown = {"order": 1, "customer": "ann", "state": "open", "amount": 309, "lines": [
            {"item": "tea", "count": 11, "price": 33, "amount": 309}, {"item": "jam", "count": 1, "price": 0, "amount": 0}]}
        self.ok(shown, "show-order", order=1)
        self.do("receive", item="tea", place="cellar", count=5)
        self.no("not-enough", {"item": "tea", "have": 5}, "ship", order=1)
        self.do("receive", item="tea", place="shelf", count=9)
        self.no("not-enough", {"item": "jam", "have": 0}, "ship", order=1)
        self.do("receive", item="jam", place="shelf", count=1)
        self.no("not-shipped", {"state": "open"}, "return", order=1, item="tea", count=1, place="x")
        self.ok({"taken": [{"item": "tea", "place": "cellar", "count": 5}, {"item": "tea", "place": "shelf", "count": 6},
                           {"item": "jam", "place": "shelf", "count": 1}]}, "ship", order=1)
        self.no("not-open", {"state": "shipped"}, "cancel", order=1)
        for number in [True, 1.0, "1", 2, None, [1]]:
            self.no("unknown-order", {}, "ship", order=number)
        self.ok({"left": 1}, "return", order=1, item="tea", count=10, place="x")
        self.no("too-many", {"left": 1}, "return", order=1, item="tea", count=2, place="x")
        self.no("too-many", {"left": 0}, "return", order=1, item="ham", count=2, place="x")
        self.ok({"undone": "return"}, "undo")
        self.ok({"left": 0}, "return", order=1, item="tea", count=11, place="x")
        self.no("nothing-to-redo", {}, "redo")
        self.ok({"order": 2}, "order", customer="b", lines=lines(a=1))
        self.do("undo")
        self.ok({"order": 2}, "order", customer="c", lines=lines(a=1))
        self.ok({"order": 2}, "cancel", order=2)
        self.ok({"order": 3}, "order", customer="c", lines=lines(a=1))

    def test_shipping_order_changes(self) -> None:
        for step, places in [(13, [("cellar", 3)]), (14, [("shelf", 2), ("cellar", 1)])]:
            self.start(step)
            self.do("receive", item="tea", place="cellar", count=5)
            self.do("receive", item="tea", place="shelf", count=2)
            self.do("order", customer="a", lines=lines(tea=3))
            self.ok({"taken": [{"item": "tea", "place": p, "count": c} for p, c in places]}, "ship", order=1)

    def test_low(self) -> None:
        self.do("receive", item="tea", place="s", count=10)
        self.ok({"item": "tea", "minimum": 5}, "minimum", item="tea", count=5)
        self.ok({"order": 1}, "order", customer="a", low=["tea"], lines=lines(tea=6))
        self.ok({"taken": [{"item": "tea", "place": "s", "count": 6}]}, "ship", order=1)
        self.ok({"undone": "ship"}, "undo")
        self.ok({"order": 1}, "cancel", order=1)
        self.ok({"undone": "cancel"}, "undo", low=["tea"])
        self.ok([{"item": "tea", "buy": 1, "orders": [1]}], "needed")
        self.ok({"redone": "cancel"}, "redo")
        self.do("recipe", kit="box", parts=lines(tea=3))
        self.ok({"count": 2}, "build", low=["tea"], kit="box", place="s", count=2)
        self.ok([{"item": "tea", "buy": 1, "orders": []}], "needed")
        self.ok({"undone": "build"}, "undo")
        self.ok({"redone": "build"}, "redo", low=["tea"])
        self.ok({"item": "tea", "minimum": 0}, "minimum", item="tea", count=0)
        self.ok({"item": "tea", "minimum": 9}, "minimum", low=["tea"], item="tea", count=9)
        self.start(16)
        self.do("receive", item="tea", place="s", count=10)
        self.do("minimum", item="tea", count=5)
        self.ok({"order": 1}, "order", customer="a", lines=lines(tea=6))
        self.ok({"taken": [{"item": "tea", "place": "s", "count": 6}]}, "ship", low=["tea"], order=1)

    def test_kits(self) -> None:
        self.no("no-recipe", {}, "build", kit="box", place="s", count=1)
        self.no("own-part", {"line": 3}, "recipe", kit="box", parts=[*lines(tea=1), *lines(tea=1), *lines(BOX=1)])
        self.ok({"kit": "box", "parts": 2}, "recipe", kit="box", parts=[*lines(tea=1, jam=1), *lines(tea=1)])
        self.do("delivery", place="s", lines=lines(tea=4, jam=9))
        self.no("not-enough", {"item": "tea", "have": 4}, "build", kit="box", place="s", count=3)
        self.do("limit", place="s", count=5)
        self.no("place-full", {"room": 0}, "build", kit="box", place="s", count=2)
        self.do("limit", place="s", count=9)
        self.ok({"count": 2}, "build", kit="box", place="s", count=2)
        self.ok(lines(box=2, jam=7), "place", place="s")

    def test_names_before_their_rule(self) -> None:
        self.start(2)
        self.do("receive", item="Tea", place="s", count=1)
        self.ok({"total": 0, "places": []}, "stock", item="tea")

    def test_undo_and_redo_restore_everything(self) -> None:
        chance = random.Random(1)
        used = set()
        for _ in range(60):
            self.start(20)
            states = [repr(self.session.shop)]
            for _ in range(80):
                command = chance.choice(sorted(CHANGES))
                pick = lambda: chance.choice("abc")
                entries = [{"item": pick(), "count": chance.randint(1, 4)} for _ in range(2)]
                call = dict(item=pick(), place=pick(), to=pick(), kit=pick(), customer=pick(), count=chance.choice([1, 2, 3, 20]),
                            price=9, percent=5, order=chance.randint(1, 3), lines=entries, parts=entries)
                source = 3 if command == "discount" else pick()
                if "ok" in self.do(command, source=source, **call):
                    used.add(command)
                    states.append(repr(self.session.shop))
                self.assertEqual(states[-1], repr(self.session.shop))
            for state in reversed(states[:-1]):
                self.assertIn("ok", self.do("undo"))
                self.assertEqual(state, repr(self.session.shop))
            self.no("nothing-to-undo", {}, "undo")
            for state in states[1:]:
                self.assertIn("ok", self.do("redo"))
                self.assertEqual(state, repr(self.session.shop))
            self.no("nothing-to-redo", {}, "redo")
        self.assertEqual(used, set(CHANGES))


if __name__ == "__main__":
    unittest.main()
