"""
The roof of a house.
"""

from __future__ import annotations

from throwaway_split_trial.shapes import rectangle_area


def roof_paint(*, width: float, height: float) -> float:
    """
    :return: The litres of paint the roof takes.
    """
    return rectangle_area(width=width, height=height) / 12
