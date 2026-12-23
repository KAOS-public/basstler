import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from names import name_key, tidy_name  # noqa: E402


def test_tidy_name_keeps_letters_and_single_spaces():
    assert tidy_name(" \t Olive \t  OIL ") == "Olive OIL"


@pytest.mark.parametrize("other", ["olive oil", "OLIVE  OIL", "\tOlive\tOil "])
def test_same_name(other):
    assert name_key("Olive Oil") == name_key(other)


@pytest.mark.parametrize("first, second", [("ß", "SS"), ("ab", "a b")])
def test_different_names(first, second):
    assert name_key(first) != name_key(second)
