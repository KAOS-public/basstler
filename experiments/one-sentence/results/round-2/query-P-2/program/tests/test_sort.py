import pytest

from test_main import run

PEOPLE = (
    "table people\nname, age, city\n"
    "Ann, 31, Rome\nBo, 25, Oslo\nCy, 40, Rome\nDi, 19, Oslo\n"
    "end\n"
)
MIXED = "table t\nv, n\nb, 1\n10, 2\nB, 3\n9, 4\n-1.5, 5\n10.0, 6\nb, 7\nend\n"
GAPS = "table t\nv, n\n, 1\n2, 2\n, 3\na, 4\n1, 5\nend\n"


def column(table, stages, index):
    out, code = run(f"{table}from t | {stages}\n")
    assert code == 0, out
    return " ".join(line.split(",")[index] for line in out.split("\n")[1:-2])


def test_example():
    out = "name,age,city\nAnn,31,Rome\nCy,40,Rome\nDi,19,Oslo\nBo,25,Oslo\n\n"
    assert run(PEOPLE + "from people | sort city desc, age\n") == (out, 0)


@pytest.mark.parametrize(
    "stages, numbers",
    [
        ("sort v", "5 4 2 6 3 1 7"),
        ("sort v desc", "1 7 3 2 6 4 5"),
        ("sort v, n desc", "5 4 6 2 3 7 1"),
        ("sort v desc, n desc", "7 1 3 6 2 4 5"),
        ("sort V, v desc", "5 4 2 6 3 1 7"),
        ("sort v desc, V", "1 7 3 2 6 4 5"),
        ("sort v, V desc, n desc", "5 4 6 2 3 7 1"),
        ("sort n desc | sort v", "5 4 6 2 3 7 1"),
        ("sort n desc|where n > 5", "7 6"),
    ],
)
def test_order(stages, numbers):
    assert column(MIXED, stages, 1) == numbers


@pytest.mark.parametrize(
    "stages, numbers",
    [
        ("sort v", "5 2 4 1 3"),
        ("sort v desc", "4 2 5 1 3"),
        ("sort v, n desc", "5 2 4 3 1"),
        ("sort v desc, n desc", "4 2 5 3 1"),
    ],
)
def test_missing_values_come_last(stages, numbers):
    assert column(GAPS, stages, 1) == numbers


def test_columns_stay_and_select_may_follow():
    query = "from people | sort AGE | select name\n"
    assert run(PEOPLE + query) == ("name\nDi\nBo\nAnn\nCy\n\n", 0)


def test_new_words_are_still_names():
    table = "table sort\nsort, desc\n1, 1\n2, 2\nend\n"
    query = "from sort | sort desc desc, sort\n"
    assert run(table + query) == ("sort,desc\n2,2\n1,1\n\n", 0)


def test_table_without_rows():
    text = "table t\na\nend\nfrom t | sort a desc\n"
    assert run(text) == ("a\n\n", 0)


@pytest.mark.parametrize(
    "stage",
    [
        "sort",
        "sort desc,",
        "sort age,",
        "sort , age",
        "sort age city",
        "sort age desc desc",
        "sort age desc city",
        "sort age, desc city",
        "sort age asc",
        "sort age DESC",
        "Sort age",
        "sort 1",
        'sort "age"',
        "sort from",
        "sort x, age asc",
    ],
)
def test_bad_query(stage):
    result = run(f"{PEOPLE}from people | {stage}\n")
    assert result == ("error line 8: bad query\n\n", 1)


@pytest.mark.parametrize(
    "stages, name",
    [
        ("sort x", "x"),
        ("sort age, Y desc, x", "Y"),
        ("sort desc", "desc"),
        ("select name | sort age", "age"),
    ],
)
def test_unknown_column(stages, name):
    result = run(f"{PEOPLE}from people | {stages}\n")
    assert result == (f"error line 8: unknown column {name}\n\n", 1)
