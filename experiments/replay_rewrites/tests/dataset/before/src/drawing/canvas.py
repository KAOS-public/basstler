"""Draws the shapes."""

from drawing.shapes import Circle


def picture() -> list[Circle]:
    """The whole picture."""
    circle = Circle.of_diameter(4)
    return [circle, circle.moved(1, 2)]
