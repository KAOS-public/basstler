"""
Names that say what they name, or that a base in another file may have chosen.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps

from elsewhere import OrderBase
from orders import WrappedOrder  # chosen by another class


class PageReader:
    """
    A page is what it reads, and no mechanism.
    """

    cache_size: int
    """
    The size of a cache.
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


class PriceCache:
    """
    Its own name says it is a cache.
    """

    def cached_price(self) -> int:
        """
        Read what it holds.
        """
        return 1


def read_wrapped_order() -> None:
    """
    The class it is named after is the one to rename.
    """
