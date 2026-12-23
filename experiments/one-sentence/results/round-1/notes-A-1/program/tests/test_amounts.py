import sys
from fractions import Fraction
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from amounts import format_number, read_amount  # noqa: E402
from recipes import parse  # noqa: E402


def test_amounts_are_kept_exactly():
    text = "# Soup\n- a: 1/3\n- b: 0.001\n- c: 1 2/3 g"
    amounts = [each.amount for each in parse(text).recipes[0].ingredients]
    assert amounts == [Fraction(1, 3), Fraction(1, 1000), Fraction(5, 3)]


@pytest.mark.parametrize("written", ["0.0", "0.000"])
def test_zero_is_no_amount(written):
    assert read_amount(written) is None


def test_nothing_is_printed_as_zero():
    assert format_number(Fraction(0)) == "0"
