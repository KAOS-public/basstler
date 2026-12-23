"""
Tests for what an order costs.
"""

from __future__ import annotations

import pytest

from basstler_playbook import print_price
from shop.order import Order
from shop.shipping import NothingToSend


def test_the_total_includes_shipping():
    """
    The total is the prices and the shipping cost.
    """
    assert Order(prices=(10.0, 2.0), country="DE").total() == 17.0


def test_an_empty_order_cannot_be_sent():
    """
    An order without prices is refused, saying what to do.
    """
    with pytest.raises(NothingToSend) as refused:
        Order(prices=(), country="DE").total()

    assert "add an item" in str(refused.value)


def test_the_command_prints_what_sending_costs(capfd):
    """
    The command prints the shipping cost alone.
    """
    print_price(country="DE")

    assert float(capfd.readouterr().out) == 5.0
