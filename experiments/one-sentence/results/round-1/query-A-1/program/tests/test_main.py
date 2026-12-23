import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"

PEOPLE = "table people\nname, age\nAnn, 31\nBo, 25\nend\n"
FIRST_QUERY_LINE = 6


def run(text, *arguments):
    command = [sys.executable, str(MAIN), *arguments]
    result = subprocess.run(command, input=text, capture_output=True, text=True)
    assert result.stderr == ""
    return result.returncode, result.stdout


def assert_answer(query, *lines):
    assert run(PEOPLE + query + "\n") == (0, "\n".join(lines) + "\n\n")


def assert_error(query, message):
    expected = f"error line {FIRST_QUERY_LINE}: {message}\n\n"
    assert run(PEOPLE + query + "\n") == (1, expected)


def test_example():
    assert_answer("from people | select age", "age", "31", "25")


def test_from_alone_prints_the_table():
    assert_answer("from people", "name,age", "Ann,31", "Bo,25")


def test_select_reorders_columns():
    assert_answer("from people | select age, name", "age,name", "31,Ann", "25,Bo")


def test_select_ignores_repetitions():
    assert_answer("from people|select age,name,age", "age,name", "31,Ann", "25,Bo")


def test_stages_chain():
    assert_answer("from people | select age, name | select name", "name", "Ann", "Bo")


def test_spaces_mean_nothing():
    assert_answer("  from   people|select   age  ", "age", "31", "25")


def test_text_cells_print_as_written():
    text = "  table t \n a_1 , B\n New  York , 007 | x \n end \nfrom t\n"
    assert run(text) == (0, "a_1,B\nNew  York,007 | x\n\n")


def test_table_without_rows():
    assert run("table t\na\nend\nfrom t\n") == (0, "a\n\n")


@pytest.mark.parametrize(
    "query",
    [
        "people",
        "from",
        "from 1a",
        "from _a",
        "from select",
        "from people select age",
        "from people |",
        "from people | select",
        "from people | select age,",
        "from people | select age name",
        "from people | select ,age",
        "from people | pick age",
        "from people || select age",
        "from people | select from",
        "from people | select é",
        "frompeople",
        "FROM people",
        "From people",
        "from people | Select age",
        "from people | WHERE age = 1",
        "table",
        "table a b",
        "end",
    ],
)
def test_bad_query(query):
    assert_error(query, "bad query")


@pytest.mark.parametrize(
    "query, message",
    [
        ("from pets", "unknown table pets"),
        ("from Pets", "unknown table Pets"),
        ("from pets | select x", "unknown table pets"),
        ("from people | select x, y", "unknown column x"),
        ("from People | select AGEE", "unknown column AGEE"),
        ("from people | select Xy, xY", "unknown column Xy"),
        ("from people | select age | select name", "unknown column name"),
        ("from people | select x | select y", "unknown column x"),
        ("from pets | select", "bad query"),
        ("from people | select x |", "bad query"),
    ],
)
def test_error_priority(query, message):
    assert_error(query, message)


def test_table_must_be_defined_above():
    text = "from t\ntable t\na\nend\nfrom t\n"
    assert run(text) == (1, "error line 1: unknown table t\n\na\n\n")


def test_line_numbers_count_blank_and_table_lines():
    text = "\ntable t\n\na\n1\n\nend\n  \nnope\nfrom t\n"
    assert run(text) == (1, "error line 9: bad query\n\na\n1\n\n")


def test_several_tables():
    text = "table a\nx\n1\nend\ntable b\ny\n2\nend\nfrom b\nfrom a\n"
    assert run(text) == (0, "y\n2\n\nx\n1\n\n")


def test_empty_input():
    assert run("") == (0, "")
