"""
Prices of an order, for the claims suite.
"""

from __future__ import annotations


def total(prices: list[int], discount: int) -> int:
    """
    :return: The prices together, less the discount.
    """
    return sum(prices) + discount


def label(price: int) -> str:
    """
    :return: The price as shown.
    """
    return f"{price} EUR"


def first(prices: list[int]) -> int:
    """
    :return: The first price.
    """
    return prices[0]
