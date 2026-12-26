"""
The value a scale setting holds in place of a named scale.
"""

from __future__ import annotations

from enum import StrEnum


class OwnScale(StrEnum):
    """
    The value of ``scale`` that says a setting chooses by its own table.
    """

    OWN = "own"
    """
    The setting's ``choices`` are the choice for each difficulty.
    """
