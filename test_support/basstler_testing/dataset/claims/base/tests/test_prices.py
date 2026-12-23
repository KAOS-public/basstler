"""
Tests of the prices before the change.
"""

from __future__ import annotations

from prices import first, label, total


def test_no_discount() -> None:
    assert total([1, 2], 0) == 3


def test_label() -> None:
    assert label(5) == "5 EUR"


def test_first() -> None:
    assert first([4, 5]) == 4
    assert first([6]) == 6
