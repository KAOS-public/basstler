from fractions import Fraction

import pytest

from amounts import format_amount, read_amount


@pytest.mark.parametrize(
    "written, value",
    [
        ("3", Fraction(3)),
        ("0.125", Fraction(1, 8)),
        ("1/3", Fraction(1, 3)),
        ("2 \t 1/3", Fraction(7, 3)),
    ],
)
def test_read_amount_is_exact(written, value):
    assert read_amount(written) == value


def test_format_amount_rounds_a_half_upwards():
    assert format_amount(Fraction(5, 1000)) == "0.01"
    assert format_amount(Fraction(25, 1000)) == "0.03"
