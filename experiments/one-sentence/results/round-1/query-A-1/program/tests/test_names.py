"""Capital and small letters make no difference in names."""
import pytest

from test_main import assert_answer, run


@pytest.mark.parametrize(
    "query, lines",
    [
        ("from People | select AGE", ["age", "31", "25"]),
        ("from PEOPLE", ["name,age", "Ann,31", "Bo,25"]),
        ("from people | select Age, NAME, age", ["age,name", "31,Ann", "25,Bo"]),
        ("from people | select NAME | select Name", ["name", "Ann", "Bo"]),
        ("from people | where AGE > 30 | select Name", ["name", "Ann"]),
        ("from people | where Name = name | select AGE", ["age", "31", "25"]),
        ('from people | where NAME = "Bo"', ["name,age", "Bo,25"]),
        ('from people | where name = "bo"', ["name,age"]),
    ],
)
def test_names_in_any_letters(query, lines):
    assert_answer(query, *lines)


def test_headings_are_written_as_in_the_input_table():
    text = "table T\nFirstName, AGE\nBo, 25\nend\n"
    queries = "from t\nfrom t | select age, firstname\n"
    expected = "FirstName,AGE\nBo,25\n\nAGE,FirstName\n25,Bo\n\n"
    assert run(text + queries) == (0, expected)


def test_table_names_that_differ_in_letters_are_one_table():
    text = "table t\na\n1\nend\ntable T\nb\n2\nend\nfrom t\n"
    assert run(text) == (0, "b\n2\n\n")


def test_columns_that_differ_in_letters_are_one_name():
    text = "table t\nv, V\n1, 2\nend\nfrom t | select V, v\n"
    assert run(text) == (0, "v\n1\n\n")


@pytest.mark.parametrize("line", ["Table t", "TABLE t"])
def test_table_word_is_written_in_small_letters(line):
    assert run(line + "\n") == (1, "error line 1: bad query\n\n")


def test_end_word_is_written_in_small_letters():
    text = "table t\nv\nEND\nend\nfrom t\n"
    assert run(text) == (0, "v\nEND\n\n")
