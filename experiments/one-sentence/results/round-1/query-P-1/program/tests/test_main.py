import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"
PEOPLE = "table people\nname, age\nAnn, 31\nBo, 25\nend\n"


def run(text, arguments=(), env=None):
    done = subprocess.run(
        [sys.executable, str(MAIN), *arguments],
        input=text.encode(),
        capture_output=True,
        check=False,
        env=env,
    )
    assert done.stderr == b""
    return done.stdout.decode(), done.returncode


def test_example():
    assert run(PEOPLE + "from people | select age\n") == ("age\n31\n25\n\n", 0)


def test_from_alone_prints_whole_table():
    assert run(PEOPLE + "from people\n") == ("name,age\nAnn,31\nBo,25\n\n", 0)


def test_empty_input():
    assert run("") == ("", 0)


def test_table_without_rows():
    assert run("table t\na, b\nend\nfrom t\n") == ("a,b\n\n", 0)


def test_spaces_and_blank_lines_mean_nothing():
    text = (
        "\n  table   t  \n\n  a ,b \n\n  x  y ,\t2 \n\n  end  \n\n"
        "   from t|select b,a   \n\n"
    )
    assert run(text) == ("b,a\n2,x  y\n\n", 0)


def test_texts_are_kept_as_written():
    text = "table t\na, b\n007x, é | from\nend\nfrom t\n"
    assert run(text) == ("a,b\n007x,é | from\n\n", 0)


def test_windows_line_endings():
    text = (PEOPLE + "from people | select age\n").replace("\n", "\r\n")
    assert run(text) == ("age\n31\n25\n\n", 0)


def test_select_orders_and_ignores_repetitions():
    query = "from people | select age, name, age\n"
    assert run(PEOPLE + query) == ("age,name\n31,Ann\n25,Bo\n\n", 0)


def test_stages_follow_each_other():
    query = "from people | select age, name | select name\n"
    assert run(PEOPLE + query) == ("name\nAnn\nBo\n\n", 0)


@pytest.mark.parametrize(
    "query",
    [
        "people",
        "from",
        "From people",
        "frompeople",
        "from people select age",
        "from people |",
        "from people || select age",
        "from people | select",
        "from people | selectage",
        "from people | select age,",
        "from people | select ,age",
        "from people | select age name",
        "from people | select 1a",
        "from people | select _a",
        "from people | select é",
        "from people | select from",
        "from people | where age",
        "from table",
        "from people;",
        "table",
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
        ("from nobody | select nothing", "unknown table nobody"),
        ("from people | select age, x, y", "unknown column x"),
        ("from People | select AGEE", "unknown column AGEE"),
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


def test_several_tables():
    text = PEOPLE + "table pets\nname\nRex\nend\nfrom pets\nfrom people\n"
    assert run(text) == ("name\nRex\n\nname,age\nAnn,31\nBo,25\n\n", 0)
