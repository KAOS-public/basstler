"""Draws the shapes."""

from __future__ import annotations

from drawing.shapes import Circle


def picture() -> list[Circle]:
    """The whole picture."""
    circle = Circle.of_diameter(6)
    return [circle, circle.moved(1, 2), Circle("blue", 5, 6, 7)]
