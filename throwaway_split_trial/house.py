"""
A house painted all over.
"""

from __future__ import annotations

from throwaway_split_trial.door import paint_for_door
from throwaway_split_trial.wall import wall_paint


def house_paint(*, width: float, height: float) -> float:
    """
    :return: The litres of paint a wall and its door take.
    """
    return wall_paint(width=width, height=height) - paint_for_door(width=1, height=2)
