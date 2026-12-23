"""
The cost of shipping, for the claims suite.
"""

from __future__ import annotations

FREE_FROM = 50
"""
The total from which shipping is free.
"""


def shipping(total: int, cost: int) -> int:
    """
    :return: What shipping an order costs.
    """
    if total >= FREE_FROM:
        return 0
    return cost
