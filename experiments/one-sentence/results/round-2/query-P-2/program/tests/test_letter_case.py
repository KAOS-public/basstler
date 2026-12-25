import pytest

from test_main import PEOPLE, run

MIXED = "table PeoPle\nName, aGe\nBo, 25\nbo, 31\nend\n"


def test_example():
    query = "from People | select AGE\n"
    assert run(PEOPLE + query) == ("age\n31\n25\n\n", 0)


@pytest.mark.parametrize(
    "query, result",
    [
        ("from people", "Name,aGe\nBo,25\nbo,31"),
        ("from PEOPLE | select AGE, name", "aGe,Name\n25,Bo\n31,bo"),
        ("from people | select age, AGE, Age", "aGe\n25\n31"),
        ("from people | select NAME | select name", "Name\nBo\nbo"),
        ("from people | where AGE > 30", "Name,aGe\nbo,31"),
        ("from people | where NAME = name | select age", "aGe\n25\n31"),
        ('from people | where name = "Bo"', "Name,aGe\nBo,25"),
        ('from people | where NAME = "bo"', "Name,aGe\nbo,31"),
        ('from people | where "Bo" = "bo"', "Name,aGe"),
    ],
)
def test_names_ignore_letter_case(query, result):
    assert run(MIXED + query + "\n") == (result + "\n\n", 0)


def test_cells_that_differ_in_case_are_different():
    text = "table t\na, b\nBo, bo\nend\nfrom t | where a = b\n"
    assert run(text) == ("a,b\n\n", 0)


def test_a_later_table_replaces_one_that_differs_only_in_case():
    text = "table t\na\n1\nend\ntable T\nB\n2\nend\nfrom t\n"
    assert run(text) == ("B\n2\n\n", 0)


def test_columns_that_differ_only_in_case_are_one_name():
    text = "table t\nx, X\n1, 2\nend\nfrom t | select X, x\n"
    assert run(text) == ("x\n1\n\n", 0)


def test_only_the_letters_of_names_are_folded():
    text = "table t\n\u212a\n1\nend\nfrom t | select k\n"
    assert run(text) == ("error line 5: unknown column k\n\n", 1)


@pytest.mark.parametrize(
    "query",
    [
        "From people",
        "FROM people",
        "from people | SELECT age",
        "from people | Where age > 1",
    ],
)
def test_words_of_the_language_are_small(query):
    assert run(PEOPLE + query + "\n") == ("error line 6: bad query\n\n", 1)


@pytest.mark.parametrize("line", ["Table u", "TABLE u"])
def test_table_is_written_small(line):
    assert run(line + "\n") == ("error line 1: bad query\n\n", 1)


def test_end_is_written_small():
    text = "table t\na\nEND\nEnd\nend\nfrom t\n"
    assert run(text) == ("a\nEND\nEnd\n\n", 0)
