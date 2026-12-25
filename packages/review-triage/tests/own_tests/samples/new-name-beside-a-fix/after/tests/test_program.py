from __future__ import annotations

import pytest
from program import first, largest, refuse_negative, total


def test_total_of_one():
    assert total([0]) == 0


def test_total_counts_every_number():
    assert total([1, 2]) == 3


def test_first_of_nothing_is_nothing():
    assert first([]) is None


def test_negative_number_is_refused():
    with pytest.raises(ValueError):
        refuse_negative(-1)


def test_largest_number():
    assert largest([1, 2]) == 2


def test_total_of_nothing():
    assert total([]) == 0
