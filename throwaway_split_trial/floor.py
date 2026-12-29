"""
The floor of a house.
"""

from __future__ import annotations

from throwaway_split_trial.shapes import area


def floor_paint(*, width: float, height: float) -> float:
    """
    :return: The litres of paint the floor takes.
    """
    return area(width=width, height=height) / 10
