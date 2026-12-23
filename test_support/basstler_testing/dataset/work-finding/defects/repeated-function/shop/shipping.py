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
        return self.weight_cost(weight=item_count) + self.volume_cost(volume=item_count)

    def weight_cost(self, *, weight: int) -> float:
        """
        :param weight: What the parcel weighs.
        :return: What the weight adds to the cost.
        """
        rate = 2.0 if self.country == "DE" else 4.0
        steps = weight // 5 + 1
        return rate * steps

    def volume_cost(self, *, volume: int) -> float:
        """
        :param volume: How large the parcel is.
        :return: What the volume adds to the cost.
        """
        factor = 2.0 if self.country == "DE" else 4.0
        parts = volume // 5 + 1
        return factor * parts
