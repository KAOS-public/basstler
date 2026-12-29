"""
Flat shapes.
"""

from __future__ import annotations


def rectangle_area(*, width: float, height: float) -> float:
    """
    :return: The area of a rectangle.
    """
    return width * height


def triangle_area(*, base: float, height: float) -> float:
    """
    :return: The area of a triangle.
    """
    return base * height / 2
