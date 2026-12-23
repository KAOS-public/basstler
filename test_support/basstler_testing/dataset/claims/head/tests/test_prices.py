"""
Tests of the prices after the change.
"""

from __future__ import annotations

from prices import first, is_large, label, total


def test_no_discount() -> None:
    assert total([1, 2], 0) == 3


def test_discount() -> None:
    assert total([1, 2], 1) == 2


def test_label() -> None:
    assert label(5) == "EUR 5"


def test_first() -> None:
    assert first([4, 5]) == 4


def test_empty_order() -> None:
    assert first([]) == 0


def test_large_price() -> None:
    assert is_large(200)
