"""
Functions, methods and a constructor at and over the limit of inputs.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import override


@dataclass(kw_only=True)
class Shelf:
    """
    A shelf whose fields are no inputs of a function.
    """

    height: int
    width: int
    depth: int
    colour: str

    def holds(self, *, height: int, width: int, depth: int) -> bool:
        return (height, width, depth) <= (self.height, self.width, self.depth)

    def paint(  # violation
        self, *, colour: str, layers: int, brush: str, hours: int
    ) -> str:
        return f"{colour} {layers} {brush} {hours}"


class LabelledShelf(Shelf):
    """
    A shelf keeping the inputs its base class chose.
    """

    def __init__(self, label: str, height: int, width: int, depth: int):  # violation
        super().__init__(height=height, width=width, depth=depth, colour=label)

    @override
    def paint(self, *, colour: str, layers: int, brush: str, hours: int) -> str:
        return colour


def measure(height: int, width: int, depth: int) -> int:
    return height * width * depth


def stack(height: int, width: int, depth: int, *shelves: Shelf, **labels: str) -> int:
    return height * width * depth * len(shelves) * len(labels)


def ignore_colour(height: int, width: int, depth: int, _colour: str) -> int:
    return height * width * depth
