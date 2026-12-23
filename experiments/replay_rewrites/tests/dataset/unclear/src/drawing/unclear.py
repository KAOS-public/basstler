"""A shape nobody can tell the kind of."""

from __future__ import annotations


def first(shapes: list) -> object:
    """The first one, moved."""
    return shapes[0].turned(90)


def shifted(shapes: list, steps: tuple[int, ...]) -> object:
    """The first one, moved by some steps."""
    return shapes[0].moved(1, *steps)
