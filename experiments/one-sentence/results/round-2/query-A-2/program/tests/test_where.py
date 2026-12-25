import pytest

from test_main import PEOPLE, run

VALUES = """table t
v
-2
7
3.50
10
Z
a
"7"
1.
.5
+1
end
"""


def kept(condition):
    """Returns the cells of VALUES that pass the condition."""
    out, code = run(VALUES + f"from t | where {condition}\n")
    assert code == 0
    return out.split("\n")[1:-2]


def test_example():
    query = 'from people | where age >= 30 | where name != "Bo"\n'
    assert run(PEOPLE + query) == ("name,age\nAnn,31\n\n", 0)


@pytest.mark.parametrize(
    "sign, names",
    [
        ("=", ["Bo"]),
        ("!=", ["Ann"]),
        ("<", []),
        ("<=", ["Bo"]),
        (">", ["Ann"]),
        (">=", ["Ann", "Bo"]),
    ],
)
def test_signs_with_and_without_spaces(sign, names):
    rows = "".join(f"{name}\n" for name in names)
    for condition in (f"age {sign} 25", f"age{sign}25"):
        query = f"from people | where {condition} | select name\n"
        assert run(PEOPLE + query) == (f"name\n{rows}\n", 0)


@pytest.mark.parametrize(
    "condition, cells",
    [
        ("v = 3.5", ["3.5"]),
        ("v = 007", ["7"]),
        ("v < 0", ["-2"]),
        ("v<-1", ["-2"]),
        ("v > 7", ["10", "Z", "a", "7", "1.", ".5", "+1"]),
        ('v = "7"', ["7"]),  # only the quoted cell is a text
        ('v = "Z"', ["Z"]),
        ('v > "Z"', ["a"]),
        ('v < "+2"', ["-2", "7", "3.5", "10", "+1"]),
    ],
)
def test_numbers_and_texts(condition, cells):
    assert kept(condition) == cells


@pytest.mark.parametrize("condition", ["1 < 2", '999 < "0"', '"Z" < "a"'])
def test_constants_on_both_sides(condition):
    assert len(kept(condition)) == 10


def test_long_numbers_are_exact():
    assert kept("10000000000000000001 = 10000000000000000000") == []


def test_two_columns():
    text = "table t\na,b\n1,1.0\n2,1\nend\nfrom t | where a = b\n"
    assert run(text) == ("a,b\n1,1\n\n", 0)


def test_quoted_text_keeps_spaces_and_bars():
    text = 'table t\na\nx | y\nx |  y\nend\nfrom t | where a = "x |  y"\n'
    assert run(text) == ("a\nx |  y\n\n", 0)
    assert run(PEOPLE + 'from people | where name = " Bo"\n') == (
        "name,age\n\n",
        0,
    )


def test_where_is_still_a_column_name():
    text = "table t\nwhere\n1\nend\nfrom t | where where = 1\n"
    assert run(text) == ("where\n1\n\n", 0)


@pytest.mark.parametrize(
    "stage",
    [
        "where",
        "where age",
        "where age =",
        "where age 30",
        "where age == 30",
        "where age < = 30",
        "where age <> 30",
        "where age ! 30",
        'where name = "Bo',
        'where name = "a"b"',
        "where name = 'Bo'",
        "where age = - 2",
        "where age = +2",
        "where age = 2.",
        "where age = .5",
        "where age = 1.2.3",
        "where age = 30a",
        "where age = ٣",
        "where age = from",
        "where age = 30 40",
        "where nope = 1 | oops",
        "select -1",
        'select "age"',
    ],
)
def test_bad_where(stage):
    out = run(PEOPLE + f"from people | {stage}\n")
    assert out == ("error line 6: bad query\n\n", 1)


@pytest.mark.parametrize(
    "stages, column",
    [
        ("where x = y", "x"),
        ("where 1 = y", "y"),
        ("select name | where age = 1", "age"),
    ],
)
def test_unknown_column(stages, column):
    out = run(PEOPLE + f"from people | {stages}\n")
    assert out == (f"error line 6: unknown column {column}\n\n", 1)


def test_unknown_column_without_rows():
    out = run("table t\na\nend\nfrom t | where b = 1\n")
    assert out == ("error line 4: unknown column b\n\n", 1)
