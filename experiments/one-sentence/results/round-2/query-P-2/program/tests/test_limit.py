import pytest

from test_let import failed, printed
from test_main import run
from test_sort import column

PEOPLE = (
    "table t\nname, age, city\n"
    "Ann, 31, Rome\nBo, 25, Oslo\nCy, 40, Rome\nDi, 19, Oslo\nEd, 50, Rome\n"
    "end\n"
)
GAPS = (
    "table t\na, b, n\n"
    ", x, 1\n1, x, 2\n, x, 3\n1.0, x, 4\n1, X, 5\n, , 6\n, x, 7\n"
    "end\n"
)


def test_example():
    query = "from t | sort age desc | first 2 by city\n"
    rows = ["Ed,50,Rome", "Cy,40,Rome", "Bo,25,Oslo", "Di,19,Oslo"]
    out = printed("name,age,city", *rows)
    assert run(PEOPLE + query) == out


@pytest.mark.parametrize(
    "stages, kept",
    [
        ("first 2", "Ann Bo"),
        ("last 2", "Di Ed"),
        ("first 0", ""),
        ("last 0", ""),
        ("first 007", "Ann Bo Cy Di Ed"),
        ("last 9", "Ann Bo Cy Di Ed"),
        (f"first {'9' * 5000}", "Ann Bo Cy Di Ed"),
        (f"last {'9' * 5000}", "Ann Bo Cy Di Ed"),
        ("first 1 by city", "Ann Bo"),
        ("last 1 by city", "Di Ed"),
        ("last 2 by city", "Bo Cy Di Ed"),
        ("first 0 by city", ""),
        ("last 0 by city", ""),
        ("first 1 by CITY, city", "Ann Bo"),
        ("first 1 by city, name", "Ann Bo Cy Di Ed"),
        ("last 3 | first 1", "Cy"),
        ("first 3|last 1 by city", "Bo Cy"),
    ],
)
def test_kept_rows(stages, kept):
    assert column(PEOPLE, stages, 0) == kept


# In GAPS, rows with a missing value count together like any other rows.
@pytest.mark.parametrize(
    "stages, numbers",
    [
        ("first 1 by a", "1 2"),
        ("last 1 by a", "5 7"),
        ("first 1 by a, b", "1 2 5 6"),
        ("last 1 by b, a", "4 5 6 7"),
        ("first 2 by a", "1 2 3 4"),
    ],
)
def test_missing_values_count_together(stages, numbers):
    assert column(GAPS, stages, 2) == numbers


def test_all_columns_stay_and_words_are_still_names():
    text = "table first\nby, last\n1, 2\n1, 3\nend\nfrom first | last 1 by by\n"
    assert run(text) == printed("by,last", "1,3")


def test_table_without_rows():
    assert run("table t\na\nend\nfrom t | last 1 by a\n") == printed("a")


@pytest.mark.parametrize(
    "stage",
    [
        "first",
        "last",
        "first -1",
        "last -0",
        "first 1.5",
        "first 1.0",
        "first 1.",
        "first +1",
        "first 1e3",
        "first 1_000",
        "first \u0663",
        "first \u00b2",
        'first "1"',
        "first age",
        "first 1 + 1",
        "first 1 2",
        "first 1 city",
        "first 1 by",
        "first 1 by city,",
        "first 1 by city name",
        "first 1 by city desc",
        "first 1 BY city",
        "first by city",
        "First 1",
        "first 1 by nothing,",
    ],
)
def test_bad_query(stage):
    assert run(f"{PEOPLE}from t | {stage}\n") == failed("bad query", PEOPLE)


@pytest.mark.parametrize("stage", ["first 0 by x, y", "last 1 by age, x"])
def test_unknown_column(stage):
    result = run(f"{PEOPLE}from t | {stage}\n")
    assert result == failed("unknown column x", PEOPLE)
