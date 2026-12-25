import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"
PEOPLE = "table people\nname, age\nAnn, 31\nBo, 25\nend\n"


def run(text):
    done = subprocess.run(
        [sys.executable, str(MAIN)], input=text.encode(), capture_output=True
    )
    assert done.stderr == b""
    return done.stdout.decode(), done.returncode


def test_example():
    assert run(PEOPLE + "from people | select age\n") == ("age\n31\n25\n\n", 0)


def test_from_alone_prints_the_whole_table():
    assert run(PEOPLE + "from people\n") == ("name,age\nAnn,31\nBo,25\n\n", 0)


def test_empty_input():
    assert run("") == ("", 0)


def test_table_without_rows():
    text = "table t\na, b\nend\nfrom t | select b\n"
    assert run(text) == ("b\n\n", 0)


def test_select_reorders_and_ignores_repetitions():
    out, code = run(PEOPLE + "from people | select age, name, age\n")
    assert (out, code) == ("age,name\n31,Ann\n25,Bo\n\n", 0)


def test_several_stages():
    query = "from people | select age, name | select name\n"
    assert run(PEOPLE + query) == ("name\nAnn\nBo\n\n", 0)


def test_spaces_and_blank_lines_mean_nothing():
    text = (
        "\n  table   t  \n\n a ,b_2 \n\n  New  York ,  x|y \n  \n  end \n"
        "\t\n  from t|select b_2 ,a  \r\n"
    )
    assert run(text) == ("b_2,a\nx|y,New  York\n\n", 0)


def test_cells_are_kept_as_written():
    text = "table t\na\nŽofie 007 -1.50 it's\nend\nfrom t\n"
    assert run(text) == ("a\nŽofie 007 -1.50 it's\n\n", 0)


def test_rows_that_look_like_the_language():
    text = "table t\na\ntable u\nfrom t\nend\nfrom t\n"
    assert run(text) == ("a\ntable u\nfrom t\n\n", 0)


@pytest.mark.parametrize(
    "query",
    [
        "select age",
        "from",
        "from people |",
        "from people select age",
        "from people | select",
        "from people | select age,",
        "from people | select , age",
        "from people | select age name",
        "from people || select age",
        "from people | order age",
        "from people | selectage",
        "from people | select 1a",
        "from people | select _a",
        "from people | select é",
        "from people | select from",
        "from select",
        "From people",
        "from people people",
        "table",
        "table from",
        "table a b",
        "end",
        "from nobody | select",
        "from people | select nothing |",
    ],
)
def test_bad_query(query):
    assert run(PEOPLE + query + "\n") == ("error line 6: bad query\n\n", 1)


@pytest.mark.parametrize(
    "query, message",
    [
        ("from nobody", "unknown table nobody"),
        ("from NoBody", "unknown table NoBody"),
        ("from nobody | select nothing", "unknown table nobody"),
        ("from people | select age, x, y", "unknown column x"),
        ("from PEOPLE | select AGEE", "unknown column AGEE"),
        ("from people | select NAME | select Age", "unknown column Age"),
        ("from people | select age | select name", "unknown column name"),
        ("from people | select x | select y", "unknown column x"),
    ],
)
def test_unknown_names(query, message):
    assert run(PEOPLE + query + "\n") == (f"error line 6: {message}\n\n", 1)


def test_table_must_be_defined_above():
    out, code = run("from people\n" + PEOPLE + "from people | select name\n")
    assert out == "error line 1: unknown table people\n\nname\nAnn\nBo\n\n"
    assert code == 1


def test_line_numbers_count_all_lines():
    out, _ = run("\n" + PEOPLE + "\nfrom x\n")
    assert out == "error line 8: unknown table x\n\n"
