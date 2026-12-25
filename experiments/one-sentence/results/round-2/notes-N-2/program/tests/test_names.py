import pytest

from names import Name


@pytest.mark.parametrize(
    "written, spelling",
    [
        ("salt", "salt"),
        (" \tOlive \t  Oil\t ", "Olive Oil"),
        ("a\u00a0 \u00a0b", "a\u00a0 \u00a0b"),
    ],
)
def test_printed_as_written_with_single_spaces(written, spelling):
    assert str(Name(written)) == spelling


def test_same_names_are_one_in_sets_and_dicts():
    assert Name("Olive  Oil") == Name(" olive oil ")
    assert len({Name("Olive Oil"), Name("OLIVE\tOIL")}) == 1


@pytest.mark.parametrize("first, second", [("ß", "SS"), ("oliveoil", "olive oil")])
def test_different_names(first, second):
    assert Name(first) != Name(second)
