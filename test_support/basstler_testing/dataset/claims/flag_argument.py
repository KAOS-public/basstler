"""
A call with a flag, for the claims suite.
"""

from __future__ import annotations


def largest_first(prices: list[int]) -> list[int]:
    """
    :return: The prices in falling order.
    """
    return sorted(prices, reverse=True)
