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

    def to_json(self) -> dict[str, Any]:  # violation
        """
        Write it as a raw JSON object.
        """


def read_order(
    payload: dict[str, Any],  # violation
    fallback: object = None,  # violation
) -> list[dict]:  # violation
    """
    Read an order.
    """
