import pytest
from test_main import run

PEOPLE = (
    "table people\nName, age, City\n"
    "Ann, 31, Rome\nBo, 25, Oslo\nCy, 40, Rome\nDi, 19, \n"
    "Ed, 52, Oslo\nFay, 33, Rome\nGus, 61, \nend\n"
)
EVERYBODY = "Ann Bo Cy Di Ed Fay Gus"


def names(stages):
    out, code = run(f"{PEOPLE}from people | {stages} | select name\n")
    assert code == 0, out
    return out.split()[1:]


@pytest.mark.parametrize(
    "stages, names_left",
    [
        ("first 2", "Ann Bo"),
        ("last 2", "Fay Gus"),
        ("first 0", ""),
        ("last 0", ""),
        ("first 007", EVERYBODY),
        ("last 7", EVERYBODY),
        ("first 100", EVERYBODY),
        ("last 100", EVERYBODY),
        ("first " + "9" * 5000, EVERYBODY),
        ("last " + "9" * 5000, EVERYBODY),
        ("first 1 by city", "Ann Bo Di"),
        ("last 1 by CITY", "Ed Fay Gus"),
        ("first 2 by city", "Ann Bo Cy Di Ed Gus"),
        ("last 2 by city", "Bo Cy Di Ed Fay Gus"),
        ("first 0 by city", ""),
        ("last 0 by city", ""),
        ("first 1 by city, name", EVERYBODY),
        ("first 1 by city, City", "Ann Bo Di"),
        ("sort age desc | first 2 by city", "Gus Ed Cy Fay Bo Di"),
        ("first 3 | last 2", "Bo Cy"),
        ("first 3 | where age > 30", "Ann Cy"),
    ],
)
def test_rows_kept(stages, names_left):
    assert names(stages) == names_left.split()


@pytest.mark.parametrize("word", ["first", "last"])
def test_all_columns_stay_without_rows_too(word):
    out = run(f"table t\na, b\nend\nfrom t | {word} 3 by b\n")
    assert out == ("a,b\n\n", 0)


@pytest.mark.parametrize(
    "rows, kept",
    [
        (["1, a", "01.0, b", "1.001, c", "1.002, d"], ["1,a", "1,c", "1,d"]),
        (["x, a", "X, b", "x, c"], ["x,a", "X,b"]),
    ],
)
def test_combinations_are_of_exact_values(rows, kept):
    table = "table t\nv, w\n" + "".join(f"{row}\n" for row in rows) + "end\n"
    out, code = run(f"{table}from t | first 1 by v\n")
    assert (out.split()[1:], code) == (kept, 0)


@pytest.mark.parametrize("word", ["first", "last", "by"])
def test_words_of_limiting_can_name_columns(word):
    table = f"table t\n{word}\n2\n2\nend\n"
    out = run(f"{table}from t | first 5 by {word} | last 1 by {word}\n")
    assert out == (f"{word}\n2\n\n", 0)


@pytest.mark.parametrize("word", ["first", "last"])
@pytest.mark.parametrize(
    "rest",
    [
        "",
        "-1",
        "- 1",
        "-0",
        "+1",
        "1.5",
        "1.0",
        "1.",
        "1e3",
        "1_000",
        "²",
        "١",
        '"1"',
        "age",
        "1 + 1",
        "(1)",
        "1 2",
        "by city",
        "1 city",
        "1 by",
        "1 by city,",
        "1 by city name",
        "1 by 2",
        "1 by from",
        "1 BY city",
    ],
)
def test_bad_limit(word, rest):
    out = run(f"{PEOPLE}from nobody | {word} {rest}\n")
    assert out == ("error line 11: bad query\n\n", 1)


@pytest.mark.parametrize("stage", ["first 0 by x, y", "last 1 by city, x, y"])
def test_first_unknown_column_is_reported(stage):
    out = run(f"{PEOPLE}from people | {stage}\n")
    assert out == ("error line 11: unknown column x\n\n", 1)
