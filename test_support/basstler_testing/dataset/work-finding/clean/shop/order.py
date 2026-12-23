"""
An order and what it costs.
"""

from __future__ import annotations

from basstler.json_model import ValidatedJSONModel

from shop.shipping import Shipping


class Order(ValidatedJSONModel):
    """
    What a customer buys, priced by :meth:`Shipping.cost` and its items.
    """

    prices: tuple[float, ...]
    """
    What each item costs.
    """

    country: str
    """
    Where it is sent.
    """

    def total(self) -> float:
        """
        :return: What the customer pays.
        """
        shipping = Shipping.from_json(data={"country": self.country})
        return sum(self.prices) + shipping.cost(item_count=len(self.prices))
