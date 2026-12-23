"""
A test, whose methods pytest calls.
"""

from __future__ import annotations

from orders import Order


class TestOrder:
    """
    pytest calls its tests on an instance.
    """

    def test_price(self) -> None:
        """
        Check nothing.
        """
        assert Order


class ShopStandIn:
    """
    A class only tests use.
    """

    def price_of(self, order: Order) -> int:
        """
        Read the order alone.
        """
        return order.price
