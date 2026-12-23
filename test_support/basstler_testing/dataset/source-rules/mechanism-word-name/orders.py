"""
Names that say how or when, each marked.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class OrderHelper:  # violation
    """
    Something about orders.
    """

    cached_total: int  # violation
    """
    The total.
    """

    def paged_orders(self) -> None:  # violation
        """
        List them.
        """


def read(
    wrapped_reader: str,  # violation
) -> None:
    """
    Read them.
    """


class WrappedOrder:  # violation
    """
    An order in paper.
    """

    lines: list[str]
    """
    What it lists.
    """
