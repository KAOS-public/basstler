"""How numbers are shown, and that rounding is only for showing."""

from fractions import Fraction

import pytest

from test_main import run
from values import format_number, show_cell


@pytest.mark.parametrize(
    "written, shown",
    [
        ("3.50", "3.5"),
        ("1.005", "1.01"),
        ("-1.005", "-1.01"),
        ("007", "7"),
        ("12.00", "12"),
        ("-0.001", "0"),
        ("-0", "0"),
        ("-0.005", "-0.01"),
        ("0.004999999999999999999999999999999999", "0"),
        ("1.00500000000000000000000000000000001", "1.01"),
        ("2.675", "2.68"),
        ("0.125", "0.13"),
        ("9.995", "10"),
        ("-007.10", "-7.1"),
        ("0.05", "0.05"),
        ("100", "100"),
        ("123456789012345678901234567890.125", "123456789012345678901234567890.13"),
        ("9" * 5000 + ".999", "1" + "0" * 5000),
    ],
)
def test_numbers_are_rounded_for_showing(written, shown):
    assert show_cell(written) == shown


@pytest.mark.parametrize(
    "number, shown",
    [(Fraction(1, 3), "0.33"), (Fraction(-2, 3), "-0.67"), (Fraction(0), "0")],
)
def test_numbers_without_finite_decimals(number, shown):
    assert format_number(number) == shown


@pytest.mark.parametrize("text", ["", "Z", "+3.50", ".5", "2.", "1e3", "v 1.005"])
def test_texts_are_shown_as_written(text):
    assert show_cell(text) == text


CLOSE = """table t
id, v
a, 1.002
b, 1.001
c, 1.0010000000000000000000000000000000001
end
"""


@pytest.mark.parametrize(
    "stages, out",
    [
        ("sort v", "b,1\nc,1\na,1\n"),
        ("sort v desc", "a,1\nc,1\nb,1\n"),
        ("where v = 1", ""),
        ("where v = 1.001", "b,1\n"),
        ("where v > 1.001", "a,1\nc,1\n"),
        ("select v, id | where v < 1.002 | sort v desc", "1,c\n1,b\n"),
    ],
)
def test_exact_values_are_compared_and_sorted(stages, out):
    header = "v,id\n" if stages.startswith("select") else "id,v\n"
    assert run(CLOSE + f"from t | {stages}\n") == (header + out + "\n", 0)
