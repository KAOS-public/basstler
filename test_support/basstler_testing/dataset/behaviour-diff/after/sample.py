"""
Functions after a change.
"""

from __future__ import annotations

import subprocess
import sys
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cached_property
from pathlib import Path


class Colour(StrEnum):
    RED = "red"
    BLUE = "blue"


@dataclass(frozen=True)
class Basket:
    colour: Colour
    fruits: list[str] = field(default_factory=list)

    @cached_property
    def size(self) -> int:
        return len(self.fruits)

    def heavier_than(self, limit: int) -> bool:
        return self.size >= limit


def halves(number: int) -> int:
    if number == 0:
        raise ValueError(number)
    return number // 2


def count_up(limit: int) -> Iterator[int]:
    yield from range(limit)


def add_fruit(fruits: list[str], fruit: str) -> None:
    fruits.append(fruit)


def announce(name: str) -> None:
    print(f"hello {name}")


def write_note(path: str) -> None:
    Path(path).write_text("note", encoding="utf-8")


def run_program(word: str) -> int:
    return subprocess.run(["true", word]).returncode


def stamped(name: str) -> dict[str, object]:
    return {"name": name.upper(), "moment": time.time_ns()}


def reformatted(first: int, second: int) -> int:
    return (
        first
        + second
    )


def doubled(number: int) -> int:
    return number + number


def quadrupled(number: int) -> int:
    return doubled(doubled(number))


def repeated(word: str) -> list[str]:
    return [word] * 5000


def repeated_in_threads(word: str) -> None:
    sys.setswitchinterval(1e-6)
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(repeated, [word] * 8))


EIGHT = doubled(4)
