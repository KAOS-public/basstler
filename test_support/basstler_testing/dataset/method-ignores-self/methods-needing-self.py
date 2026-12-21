"""
Methods that use their instance, or that something requires to be methods.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from functools import cached_property

from orders.base import OrderBase
from orders.registry import registered


class Order(ABC):
    """
    An order.
    """

    def total(self) -> int:
        """
        Use the instance in a nested function.
        """
        return (lambda: self.price)()

    def description(self) -> str:
        """
        Use the instance through ``super``.
        """
        return super().__repr__()

    def __len__(self) -> int:
        """
        Python calls it.
        """
        return 1

    @abstractmethod
    def ship(self) -> str:
        """
        Every order ships.
        """
        return "shipped"

    def cancel(self) -> str:
        """
        A stub raises only.
        """
        raise NotImplementedError

    def refund(self) -> int:
        """
        The class below overrides it.
        """
        return 0

    def before_shipping(self) -> None:
        """
        A hook's default does nothing.
        """
        return None

    def is_ready(self) -> bool:
        """
        A hook's default answers with a constant.
        """
        return False

    @cached_property
    def read_lines(self) -> list[str]:
        """
        Each instance has a list of its own.
        """
        return list("")

    @registered
    def invoice(self) -> int:
        """
        The decorator is unknown.
        """
        return 0

    @staticmethod
    def currency() -> str:
        """
        It takes no instance.
        """
        return "EUR"


class PaidOrder(Order):
    """
    An order that was paid.
    """

    def refund(self) -> int:
        """
        Override the base.
        """
        return 1


class ForeignOrder(OrderBase):
    """
    Its base may declare the method.
    """

    def tariff(self) -> int:
        """
        Perhaps an override.
        """
        return 1


def sample_class() -> type:
    """
    :return: A class standing in for one a test needs.
    """

    class Sample:
        """
        A sample.
        """

        def double(self, number: int) -> int:
            """
            Double it.
            """
            return 2 * number

    return Sample


class TestOrder:
    """
    pytest calls its tests on an instance.
    """

    def test_price(self) -> None:
        """
        Check nothing.
        """
        assert Order
