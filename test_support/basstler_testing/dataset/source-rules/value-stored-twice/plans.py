"""
The classes values are of.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TypedDict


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


class PlanContext(TypedDict):
    """
    A dictionary, whose values are read by key.
    """

    plan: Plan
    """
    The plan.
    """


class Version:
    """
    A class declaring constants of its own type.
    """

    lowest: Version
    """
    The lowest there is.
    """

    highest: Version
    """
    The highest there is.
    """
