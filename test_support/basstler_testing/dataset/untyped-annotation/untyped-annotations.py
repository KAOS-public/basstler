"""
Annotations that leave a type out, each marked.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class Order:
    """
    An order.
    """

    lines: dict  # violation
    """
    What was ordered.
    """

    notes: list[dict]  # violation
    """
    What the buyer wrote.
    """


def read_order(
    payload: dict[str, Any],  # violation
    fallback: object = None,  # violation
) -> list[dict]:  # violation
    """
    Read an order.
    """
