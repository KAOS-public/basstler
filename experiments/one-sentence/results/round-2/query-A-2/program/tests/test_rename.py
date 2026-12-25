"""The stage `rename`, and that no stage gives two columns the same name."""

import pytest

from test_main import PEOPLE, run

TWICE = """table t
A,b,a
1,2,3
end
"""


def check_error(text, message):
    line = text.count("\n")
    assert run(text) == (f"error line {line}: {message}\n\n", 1)


def test_renamings_happen_at_once_and_columns_keep_their_places():
    text = "table people\nname,city\nAnn,Oslo\nend\n"
    out = run(text + "from people | rename name as city, city as name\n")
    assert out == ("city,name\nAnn,Oslo\n\n", 0)


@pytest.mark.parametrize(
    "stages, heading",
    [
        ("rename AGE as Years", "name,Years"),
        ("rename name as Name", "Name,age"),
        ("rename age as as", "name,as"),
        ("rename age as x | rename x as y", "name,y"),
    ],
)
def test_new_names_are_written_as_in_the_query(stages, heading):
    out = run(PEOPLE + f"from people | {stages}\n")
    assert out == (f"{heading}\nAnn,31\nBo,25\n\n", 0)


def test_later_stages_use_the_new_names():
    query = "from people | rename age as years | where years > 30 | select years\n"
    assert run(PEOPLE + query) == ("years\n31\n\n", 0)


def test_renaming_leaves_the_input_table_as_it_was():
    out = run(PEOPLE + "from people | rename age as x\nfrom people | select age\n")
    assert out == ("name,x\nAnn,31\nBo,25\n\nage\n31\n25\n\n", 0)


@pytest.mark.parametrize(
    "query",
    [
        "from people | rename",
        "from people | rename age",
        "from people | rename age as",
        "from people | rename age x",
        "from people | rename age AS x",
        "from people | rename age as x,",
        "from people | rename age as 1",
        "from people | rename age as select",
        "from people | rename age as x, age as y",
        "from people | rename age as x, AGE as x",
        "from nobody | rename nope as x, Nope as y",
    ],
)
def test_bad_query(query):
    check_error(PEOPLE + query + "\n", "bad query")


@pytest.mark.parametrize(
    "stages, message",
    [
        ("rename x as y", "unknown column x"),
        ("rename age as name, x as y, z as w", "unknown column x"),
        ("rename age as name", "duplicate column name"),
        ("rename age as NAME", "duplicate column NAME"),
        ("rename name as AGE", "duplicate column age"),
        ("rename name as x, age as X", "duplicate column X"),
        ("rename age as name | select nope", "duplicate column name"),
        ("select nope | rename age as name", "unknown column nope"),
    ],
)
def test_errors(stages, message):
    check_error(PEOPLE + f"from people | {stages}\n", message)


@pytest.mark.parametrize("stage", ["where b = 9", "sort b", "rename b as c"])
def test_no_stage_passes_on_two_columns_of_the_same_name(stage):
    check_error(TWICE + f"from t | {stage}\n", "duplicate column a")


def test_unknown_names_come_before_duplicates():
    check_error(TWICE + "from t | where x = 1\n", "unknown column x")


def test_stages_that_remove_the_duplicate_succeed():
    out = run(TWICE + "from t | select a, b\nfrom t | rename a as c\nfrom t\n")
    assert out == ("A,b\n1,2\n\nc,b,a\n1,2,3\n\nA,b,a\n1,2,3\n\n", 0)


def test_duplicate_heading_is_shown_like_a_number():
    text = "table t\n007,007\n1,2\nend\nfrom t | where 1 = 1\n"
    check_error(text, "duplicate column 7")
