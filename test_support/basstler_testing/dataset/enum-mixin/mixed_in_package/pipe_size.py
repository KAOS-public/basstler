"""
Two dataclasses, one of which the enum of the sibling module mixes in.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PipeSize:
    """
    Mixed in by an enum of another module.
    """

    inner_diameter: float
    """
    In millimetres.
    """


@dataclass(frozen=True)  # violation
class PipeOffer:
    """
    Named in the enum's module, but not mixed in.
    """

    price: float
    """
    In euros.
    """
