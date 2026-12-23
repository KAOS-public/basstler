"""Reading and checking the fields of a call."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from errors import Refusal

LARGEST_AMOUNT = 1_000_000
LONGEST_NAME = 20
LETTERS = "abcdefghijklmnopqrstuvwxyz"
NAME_CHARACTERS = LETTERS + "0123456789-"
SMALL_LETTERS = str.maketrans(LETTERS.upper(), LETTERS)


@dataclass(frozen=True)
class Line:
    """An item with a number of pieces, as given in a list of a call."""

    item: str
    count: int


@dataclass(frozen=True)
class Fields:
    """The fields of one call or of one entry of a list in it."""

    values: dict[str, Any]
    step: int
    """The number of the last requirement that holds."""

    def name(self, field: str) -> str:
        """The name under a key, in its stored form."""
        value = self.values.get(field)
        if not isinstance(value, str):
            raise Refusal("bad-name", field=field)
        if self.step < 3:
            return value
        name = value.strip(" ").translate(SMALL_LETTERS)
        right = (
            1 <= len(name) <= LONGEST_NAME
            and name[0] in LETTERS
            and all(character in NAME_CHARACTERS for character in name)
        )
        if not right:
            raise Refusal("bad-name", field=field)
        return name

    def amount(
        self, field: str, least: int = 1, most: int = LARGEST_AMOUNT
    ) -> int:
        """The number under a key that says how many or how much."""
        value = self.values.get(field)
        if type(value) is not int:
            raise Refusal("bad-count", field=field)
        if self.step >= 4 and not least <= value <= most:
            raise Refusal("bad-count", field=field)
        return value

    def lines(self, field: str) -> list[Line]:
        """The checked entries of a list of items with counts."""
        entries = self.values.get(field)
        if not isinstance(entries, list) or not entries:
            raise Refusal("bad-list", field=field)

        def read(entry: Any) -> Line:
            fields = Fields(entry if isinstance(entry, dict) else {}, self.step)
            return Line(fields.name("item"), fields.amount("count"))

        return each_entry(entries, read)


def each_entry(entries: list[Any], action: Callable[[Any], Any]) -> list[Any]:
    """Carry out an action for each entry; a refusal tells the entry's position."""
    results = []
    for position, entry in enumerate(entries, start=1):
        try:
            results.append(action(entry))
        except Refusal as refusal:
            raise Refusal(refusal.code, **refusal.details, line=position) from None
    return results


def joined(lines: list[Line]) -> list[Line]:
    """The lines with several entries for one item added up at the first one."""
    counts: dict[str, int] = {}
    for line in lines:
        counts[line.item] = counts.get(line.item, 0) + line.count
    return [Line(item, count) for item, count in counts.items()]
