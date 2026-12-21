"""
Names that say what they name, or that a base in another file may have chosen.
"""

from __future__ import annotations

from orders.base import OrderBase


class PageReader:
    """
    A page is what it reads, and no mechanism.
    """

    cache_size: int
    """
    The size of a cache.
    """


class OrderReader(OrderBase):
    """
    Its base may declare the method.
    """

    def cached_orders(self) -> None:
        """
        List them.
        """
