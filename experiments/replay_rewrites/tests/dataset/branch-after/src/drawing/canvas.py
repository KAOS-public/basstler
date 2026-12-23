"""Draws the shapes."""

from __future__ import annotations

from drawing.shapes import Circle


def picture() -> list[Circle]:
    """The whole picture."""
    circle = Circle.from_diameter(diameter=6)
    return [
        circle,
        circle.moved(right=1, down=2),
        Circle(colour="blue", left=5, top=6, radius=7),
    ]
