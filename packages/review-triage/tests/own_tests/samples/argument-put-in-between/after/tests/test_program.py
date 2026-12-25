from __future__ import annotations

from program import Basket, total


def test_basket_with_prices_has_no_names():
    assert Basket([1]).names() == []


def test_basket_is_empty():
    basket = Basket([1])
    assert basket.items == []


def test_total():
    assert total([1]) == 1
