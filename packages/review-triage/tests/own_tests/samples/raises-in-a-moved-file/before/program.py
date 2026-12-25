from __future__ import annotations

from amounts import amount_of


def total(lines: list[str]) -> int:
    return sum(amount_of(line) for line in lines)
