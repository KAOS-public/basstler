"""Draws the shapes."""

from __future__ import annotations

from drawing.shapes import Circle


def picture() -> list[Circle]:
    """The whole picture."""
    circle = Circle.from_diameter(diameter=4)
    return [circle, circle.moved(right=1, down=2)]
