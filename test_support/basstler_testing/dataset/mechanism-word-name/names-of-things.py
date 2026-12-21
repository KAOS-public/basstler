"""
Names that say what they name, or that a base in another file may have chosen.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps

from orders.base import OrderBase, WrappedOrder


class PageReader:
    """
    A page is what it reads, and no mechanism.
    """

    cache_size: int
    """
    The size of a cache.
    """


class TestCachedOrders:
    """
    A test names the subject it tests.
    """

    def test_a_wrapped_line_is_read(self, frame_wrapped_order: str) -> None:
        """
        Read nothing.
        """


def count_lines(wrapped_order: WrappedOrder | None) -> int:
    """
    The parameter is named after its type.
    """
    return len(wrapped_order.lines)


def logged(function: Callable[[], None]) -> Callable[[], None]:
    """
    A decorator's inner function has the name every decorator gives it.
    """

    @wraps(function)
    def wrapper() -> None:
        function()

    return wrapper


class OrderReader(OrderBase):
    """
    Its base may declare the method.
    """

    def cached_orders(self) -> None:
        """
        List them.
        """
