from fractions import Fraction

import pytest

from amounts import format_amount, read_amount


@pytest.mark.parametrize(
    "written, printed",
    [
        ("2.50", "2.5"),
        ("1/3", "0.33"),
        ("2/3", "0.67"),
        ("1/8", "0.13"),
        ("4/2", "2"),
        ("100", "100"),
        ("100.00", "100"),
        ("1.05", "1.05"),
        ("1.005", "1.01"),
        ("1.00499999999999999999999", "1"),
        ("2.675", "2.68"),
        ("0.995", "1"),
        ("99.999", "100"),
        ("0.015", "0.02"),
        ("0.005", "0.01"),
        ("0.0049", "0.01"),
        ("1/1000", "0.01"),
        ("1 1/3", "1.33"),
        ("12345678901234567890.125", "12345678901234567890.13"),
        ("9" * 5000, "9" * 5000),
        ("9" * 5000 + ".5", "9" * 5000 + ".5"),
        ("1/" + "9" * 5000, "0.01"),
    ],
)
def test_read_and_print(written, printed):
    assert format_amount(read_amount(written)) == printed


def test_reading_is_exact():
    assert 3 * read_amount("1/3") == 1
    assert read_amount("0.1") + read_amount("0.2") == Fraction(3, 10)
