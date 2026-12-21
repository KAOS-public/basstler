"""
Attributes read no further than an input holds them, and chains that start at no input.
"""

from __future__ import annotations

import os

import pytest

from orders.models import Buyer, Order


class Shop:
    """
    A shop.
    """

    def report(self, order: Order, buyer: Buyer) -> str:
        """
        Read what each input holds.
        """
        buyer = buyer.account.owner_of(buyer)
        order.buyer.normalize()
        order.status.value.upper()
        order.Status.PAID.name.upper()
        order.__class__.__name__.upper()
        os.path.sep.join(buyer.account.owner)
        return self.owner.address + order.lines[0].price.amount

    @classmethod
    def currency(cls) -> str:
        """
        Read the class.
        """
        return cls.locale.currency.name


@pytest.fixture
def buyer(order: Order) -> Buyer:
    """
    pytest decides what a fixture is given.
    """
    return order.account.buyer


def test_a_buyer_has_a_name(order: Order) -> None:
    """
    pytest decides what a test is given.
    """
    assert order.buyer.name
