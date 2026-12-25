import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"

PEOPLE = """table people
name, age
Ann, 31
Bo, 25
end
"""


def run(text, *arguments):
    command = [sys.executable, str(MAIN), *arguments]
    done = subprocess.run(command, input=text, capture_output=True, text=True)
    assert done.stderr == ""
    return done.stdout, done.returncode


def test_example():
    assert run(PEOPLE + "from people | select age\n") == ("age\n31\n25\n\n", 0)


def test_from_alone_prints_the_whole_table():
    assert run(PEOPLE + "from people\n") == ("name,age\nAnn,31\nBo,25\n\n", 0)


def test_select_reorders_and_ignores_repetitions():
    out = run(PEOPLE + "from people | select age, name, age\n")
    assert out == ("age,name\n31,Ann\n25,Bo\n\n", 0)


def test_stages_follow_each_other():
    out = run(PEOPLE + "from people | select age, name | select name\n")
    assert out == ("name\nAnn\nBo\n\n", 0)


def test_spaces_and_blank_lines_mean_nothing():
    text = (
        "\n  table   t  \n\n a ,b\n  New York ,  007 \n\n end \n\n"
        "  from t|select b,a  \n \t \n"
    )
    assert run(text) == ("b,a\n7,New York\n\n", 0)


def test_table_without_rows():
    assert run("table t\na\nend\nfrom t\n") == ("a\n\n", 0)


def test_no_input():
    assert run("") == ("", 0)


@pytest.mark.parametrize(
    "query",
    [
        "select age",
        "from",
        "frompeople",
        "from people |",
        "from people select age",
        "from people | select",
        "from people | select age,",
        "from people | select age name",
        "from people | select ,age",
        "from people | pick age",
        "from people || select age",
        "from 1people",
        "from _people",
        "from people | select âge",
        "from select",
        "from people | select from",
        "from people;",
        "table",
        "end",
        "from nobody | select",
        "from people | select nope | oops",
    ],
)
def test_bad_query(query):
    assert run(PEOPLE + query + "\n") == ("error line 6: bad query\n\n", 1)


@pytest.mark.parametrize(
    "query, message",
    [
        ("from nobody | select nope", "unknown table nobody"),
        ("from Peoples", "unknown table Peoples"),
        ("from people | select age, x, y", "unknown column x"),
        ("from people | select age | select name", "unknown column name"),
    ],
)
def test_unknown_names(query, message):
    assert run(PEOPLE + query + "\n") == (f"error line 6: {message}\n\n", 1)


def test_table_must_be_defined_above():
    out = run("from people\n" + PEOPLE)
    assert out == ("error line 1: unknown table people\n\n", 1)


def test_errors_count_all_lines_and_later_queries_still_run():
    out = run("\n" + PEOPLE + "\noops\nfrom people | select name\n")
    assert out == ("error line 8: bad query\n\nname\nAnn\nBo\n\n", 1)
