"""
Functions taking a value and reading the module's own of the same class, each marked.
"""

from __future__ import annotations

from orders.models import Order, Shop

NUMBER = 7
"""
The number of the recorded order.
"""

ORDER = Order(Shop("corner"), NUMBER)
"""
The recorded order.
"""


def describe(order: Order) -> str:  # violation
    """
    Read what the recorded order was built from.
    """
    return f"{order.shop} {NUMBER}"


def compare(order: Order | None) -> bool:  # violation
    """
    Read the recorded order.
    """
    return order == ORDER
