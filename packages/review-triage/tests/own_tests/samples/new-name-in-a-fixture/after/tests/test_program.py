from __future__ import annotations

import program
import pytest


def test_total_of_numbers(numbers):
    assert program.total(numbers) == 3


def test_total_of_one_number(one_number):
    assert program.total(one_number) == 1


@pytest.mark.parametrize("number", [0, 1, 2])
def test_total_of(number):
    assert program.total([number]) == number
