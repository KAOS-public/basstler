"""
Values whose keys are not read by fixed names, or that are no raw dictionary.
"""

from __future__ import annotations

from typing import Any


def first(order: Any) -> str:
    """
    Read a key of something that need not be a dictionary.
    """
    return order["buyer"]


def total(prices: dict[str, int]) -> int:
    """
    The values have a type.
    """
    return prices["total"]


def lookup(views: dict[str, Any], name: str) -> object:
    """
    Any key may be asked for.
    """
    return views[name]


def record(answers: dict[str, Any]) -> None:
    """
    Write a key without reading one.
    """
    answers["buyer"] = 1


def payload() -> dict[str, Any]:
    """
    Nothing in the file reads what it returns.
    """
    return {"buyer": 1}
