import pytest

from names import Name


@pytest.mark.parametrize(
    "first, second",
    [
        ("Olive  Oil", "olive oil"),
        (" \tolive\t \toil ", "OLIVE OIL"),
        ("ÄPFEL", "äpfel"),
    ],
)
def test_same_names(first, second):
    assert Name(first) == Name(second)
    assert hash(Name(first)) == hash(Name(second))


@pytest.mark.parametrize(
    "first, second",
    [("Maß", "MASS"), ("olive oil", "oliveoil"), ("a\u00a0b", "a b")],
)
def test_different_names(first, second):
    assert Name(first) != Name(second)


def test_printed_as_written_with_single_spaces():
    assert str(Name(" Olive \t  OIL ")) == "Olive OIL"


def test_first_spelling_is_kept():
    names = dict.fromkeys([Name("Olive Oil"), Name("olive  oil")])
    assert [str(name) for name in names] == ["Olive Oil"]
