from fractions import Fraction

import pytest

from amounts import format_amount, format_number, read_number


@pytest.mark.parametrize(
    "written, value",
    [
        ("7", Fraction(7)),
        ("0.1", Fraction(1, 10)),
        ("0.12345678901234567891", Fraction(12345678901234567891, 10**20)),
        ("2/3", Fraction(2, 3)),
        ("1 \t 2/3", Fraction(5, 3)),
    ],
)
def test_numbers_are_read_exactly(written, value):
    assert read_number(written) == value


@pytest.mark.parametrize(
    "value, printed",
    [
        (Fraction(0), "0"),
        (Fraction(10), "10"),
        (Fraction(100), "100"),
        (Fraction(5, 2), "2.5"),
        (Fraction(201, 20), "10.05"),
        (Fraction(2, 3), "0.67"),
        (Fraction(1, 200), "0.01"),
        (Fraction(1, 201), "0"),
        (Fraction(1005, 1000), "1.01"),
        (Fraction(999, 1000), "1"),
        (Fraction(-3, 2), "-1.5"),
        (Fraction(-1, 8), "-0.12"),
        (10**30 + Fraction(1, 4), "1" + "0" * 30 + ".25"),
    ],
)
def test_format_number(value, printed):
    assert format_number(value) == printed


@pytest.mark.parametrize(
    "amount, printed",
    [
        (Fraction(1, 10**9), "0.01"),
        (Fraction(1, 201), "0.01"),
        (Fraction(3, 200), "0.02"),
        (Fraction(7), "7"),
    ],
)
def test_an_amount_is_never_printed_as_zero(amount, printed):
    assert format_amount(amount) == printed
