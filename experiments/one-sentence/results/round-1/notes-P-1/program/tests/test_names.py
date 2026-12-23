import pytest

from names import first_spellings, line_order, name_key, tidy_name


@pytest.mark.parametrize(
    "written, tidy",
    [
        ("Olive Oil", "Olive Oil"),
        (" \tOlive \t  Oil\t ", "Olive Oil"),
        ("a\tb", "a b"),
        ("a\xa0\xa0b", "a\xa0\xa0b"),
        ("", ""),
    ],
)
def test_tidy_name(written, tidy):
    assert tidy_name(written) == tidy


@pytest.mark.parametrize(
    "first, second, same",
    [
        ("Olive  Oil", "olive oil", True),
        (" OLIVE\tOIL ", "olive oil", True),
        ("CRÈME", "crème", True),
        ("STRAẞE", "straße", True),
        ("ΟΔΟΣ", "οδος", True),
        ("straße", "STRASSE", False),
        ("olive oil", "oliveoil", False),
        ("a b", "a\xa0b", False),
        ("creme", "crème", False),
    ],
)
def test_same_names(first, second, same):
    assert (name_key(first) == name_key(second)) is same


def test_line_order():
    lines = [("b", None), ("a b", None), ("A", "l"), ("a", "cup"), ("a", None)]
    assert sorted(lines, key=lambda line: line_order(*line)) == [
        ("a", None),
        ("a", "cup"),
        ("A", "l"),
        ("a b", None),
        ("b", None),
    ]


def test_first_spellings():
    names = ["Salt", "egg", "SALT", "Egg"]
    assert first_spellings(names) == {"salt": "Salt", "egg": "egg"}
