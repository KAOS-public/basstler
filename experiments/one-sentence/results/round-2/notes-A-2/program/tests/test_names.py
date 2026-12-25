import pytest

from names import Name


@pytest.mark.parametrize("written", ["Olive Oil", " \tOlive \t  Oil\t "])
def test_name_is_printed_with_single_spaces(written):
    assert str(Name(written)) == "Olive Oil"
    assert f"{Name(written)}" == "Olive Oil"


@pytest.mark.parametrize(
    "first, second",
    [("Olive  Oil", "olive oil"), (" ÄPFEL ", "äpfel"), ("ΟΔΟΣ", "οδος")],
)
def test_same_names(first, second):
    assert Name(first) == Name(second)
    assert not Name(first) != Name(second)
    assert hash(Name(first)) == hash(Name(second))


@pytest.mark.parametrize("first, second", [("ß", "SS"), ("olive oil", "oliveoil")])
def test_different_names(first, second):
    assert Name(first) != Name(second)
    assert not Name(first) == Name(second)


def test_first_spelling_stays_as_a_key():
    totals = {}
    for written in ["Olive  Oil", "olive oil"]:
        name = Name(written)
        totals[name] = totals.get(name, 0) + 1
    assert [(str(name), count) for name, count in totals.items()] == [("Olive Oil", 2)]


@pytest.mark.parametrize("written", ["", " \t "])
def test_blank_name_is_empty(written):
    assert not Name(written)
