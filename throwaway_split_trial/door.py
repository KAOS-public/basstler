"""
The door of a house.
"""

from __future__ import annotations

from throwaway_split_trial.shapes import rectangle_area


def paint_for_door(*, width: float, height: float) -> float:
    """
    :return: The litres of paint the door takes.
    """
    return rectangle_area(width=width, height=height) / 10
