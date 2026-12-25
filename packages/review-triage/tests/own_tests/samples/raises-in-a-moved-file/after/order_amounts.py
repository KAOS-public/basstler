from __future__ import annotations


def amount_of(line: str) -> int:
    return int(line.partition(":")[2] or 0)
