"""
Prices of an order, for the claims suite.
"""

from __future__ import annotations


def total(prices: list[int], discount: int) -> int:
    """
    :return: The prices together, less the discount.
    """
    return sum(prices) - discount


def label(price: int) -> str:
    """
    :return: The price as shown.
    """
    return f"EUR {price}"


def first(prices: list[int]) -> int:
    """
    :return: The first price, nothing for an empty order.
    """
    if not prices:
        return 0
    return prices[0]


def is_large(price: int) -> bool:
    """
    :return: Whether the price needs an approval.
    """
    return price > 100
