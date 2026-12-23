"""
What sending an order costs.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.json_model import ValidatedJSONModel
from krrood.exceptions import DataclassException


@dataclass(kw_only=True)
class NothingToSend(DataclassException, ValueError):
    """
    Raised when an order holds no item.
    """

    def error_message(self) -> str:
        return "the order holds no item"

    def suggest_correction(self) -> str:
        return "add an item to the order's prices"


class Shipping(ValidatedJSONModel):
    """
    How an order is sent.
    """

    country: str
    """
    Where it is sent.
    """

    def cost(self, *, item_count: int) -> float:
        """
        :param item_count: How many items are sent.
        :return: What sending them costs.
        :raises NothingToSend: When there are none.
        """
        if item_count == 0:
            raise NothingToSend()
        return 5.0 if self.country == "DE" else self.cost_abroad(item_count=item_count)

    def cost_abroad(self, *, item_count: int) -> float:
        """
        :param item_count: How many items are sent.
        :return: What sending them to another country costs.
        """
        if item_count > 10:
            return 20.0
        return 9.0
