"""
Functions whose parameter and module values are different concepts, or one the caller
may leave out.
"""

from __future__ import annotations

from orders.models import Order, Shop

LIMIT = int("7")
"""
How many orders fit.
"""

recorded_order = Order(LIMIT)
"""
The recorded order.
"""


def is_full(count: int) -> bool:
    """
    A builtin type names no concept.
    """
    return count > LIMIT


def describe(shop: Shop) -> str:
    """
    A shop is no order.
    """
    return f"{shop} {recorded_order}"


def recorded(order: Order = recorded_order) -> str:
    """
    The default is not read in the body.
    """
    return str(order)


def renamed(order: Order) -> Order:
    """
    The local name hides the module's.
    """
    recorded_order = order
    return recorded_order
