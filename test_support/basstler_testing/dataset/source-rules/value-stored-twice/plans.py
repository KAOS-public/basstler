"""
The classes values are of.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Plan:
    """
    A plan.
    """

    name: str
    """
    What it is called.
    """


@dataclass
class PlanItem:
    """
    A piece of work.
    """

    plan: Plan
    """
    The plan it belongs to.
    """

    name: str
    """
    What it is called.
    """

    next_plan: Plan | None = None
    """
    A plan it may have.
    """
