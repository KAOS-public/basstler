"""
Values beside the object holding them.
"""

from __future__ import annotations

from dataclasses import dataclass

from plans import Plan, PlanContext, PlanItem


@dataclass
class RankedItem:
    """
    An item in its place.
    """

    item: PlanItem
    """
    The item.
    """

    plan: Plan  # violation
    """
    The plan the item has already.
    """

    next_plan: Plan
    """
    A value the item may lack.
    """

    name: str
    """
    A text of the same name may say something else.
    """


def rank(
    item: PlanItem,
    plan: Plan,  # violation
) -> None:
    """
    Take the plan twice.
    """


def move(item: PlanItem | None, plan: Plan) -> None:
    """
    There may be no item to read the plan from.
    """


def show(context: PlanContext, plan: Plan) -> None:
    """
    A dictionary has no fields.
    """
