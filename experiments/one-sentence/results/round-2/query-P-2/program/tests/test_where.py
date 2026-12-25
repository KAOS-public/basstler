import pytest

from test_main import PEOPLE, run

MIXED = 'table t\nv\n-2\n3.50\n10\nZ\na\nab\n7a\n+1\n.5\n1.\n"7"\n\u00e9\nend\n'
NUMBERS = ["-2", "3.5", "10"]
TEXTS = ["Z", "a", "ab", "7a", "+1", ".5", "1.", "7", "\u00e9"]


def kept(table, condition):
    out, code = run(f"{table}from t | where {condition}\n")
    assert code == 0, out
    return out.split("\n")[1:-2]


def test_example():
    query = 'from people | where age >= 30 | where name != "Bo"\n'
    assert run(PEOPLE + query) == ("name,age\nAnn,31\n\n", 0)


@pytest.mark.parametrize(
    "sign, names",
    [
        ("=", "Bo"),
        ("!=", "Al Cy"),
        ("<", "Al"),
        ("<=", "Al Bo"),
        (">", "Cy"),
        (">=", "Bo Cy"),
    ],
)
def test_signs(sign, names):
    table = "table t\nn, x\nAl, 1\nBo, 2\nCy, 3\nend\n"
    rows = kept(table, f"x {sign} 2")
    assert [row.split(",")[0] for row in rows] == names.split()


@pytest.mark.parametrize(
    "condition, expected",
    [
        ("v = 3.5", ["3.5"]),
        ("v = 010.00", ["10"]),
        ("v < 0", ["-2"]),
        ("v >= -2", NUMBERS + TEXTS),
        ('v < "Z"', NUMBERS + ["7a", "+1", ".5", "1.", "7"]),
        ('v > "Z"', ["a", "ab", "\u00e9"]),
        ('v = "10"', []),
        ('v = "7a"', ["7a"]),
        ('v != "a"', [v for v in NUMBERS + TEXTS if v != "a"]),
        ("v > 999999", TEXTS),
        ("3.5 = v", ["3.5"]),
        ("v = v", NUMBERS + TEXTS),
        ("1 < 2", NUMBERS + TEXTS),
        ('"7" = 7', []),
        ('7 < "7"', NUMBERS + TEXTS),
    ],
)
def test_comparisons(condition, expected):
    assert kept(MIXED, condition) == expected


def test_numbers_are_exact():
    table = "table t\nv\n10000000000000000001\n0.10000000000000000001\nend\n"
    assert kept(table, "v = 10000000000000000000") == []
    assert kept(table, "v = 0.1") == []


def test_negative_zero_and_empty_cells():
    table = "table t\nv, w\n-0, 0.0\n, x\nend\n"
    assert kept(table, "v = w") == ["0,0"]
    assert kept(table, "v > 5") == []


def test_quoted_text_keeps_bars_and_spaces():
    table = "table t\nv\na  | b\na | b\nend\n"
    assert kept(table, 'v = "a  | b" | select v') == ["a  | b"]
    assert kept(table, 'v = " a | b"') == []


def test_no_spaces_are_needed():
    assert kept(MIXED, 'v<=-2|where"a"!="b"') == ["-2"]


def test_where_is_still_a_name():
    table = "table where\nwhere\n1\nend\n"
    query = "from where | where where = 1\n"
    assert run(table + query) == ("where\n1\n\n", 0)


@pytest.mark.parametrize(
    "condition",
    [
        "",
        "age",
        "age =",
        "= 1",
        "age == 1",
        "age ! = 1",
        "age < = 1",
        "age <> 1",
        "age => 1",
        "age = - 1",
        "age = +1",
        "age = .5",
        "age = 5.",
        "age = 1.2.3",
        "age = 1e3",
        "age = 30a",
        "age = \u0663",
        'age = "Bo',
        'age = "a"b"',
        "age = 'Bo'",
        "age = from",
        "age = 1 2",
        "age = 1 = 1",
        "nothing = 1 |",
    ],
)
def test_bad_condition(condition):
    query = f"from people | where {condition}\n"
    assert run(PEOPLE + query) == ("error line 6: bad query\n\n", 1)


@pytest.mark.parametrize("query", ['from "people"', 'from people | select "age"'])
def test_quoted_text_is_no_name(query):
    assert run(PEOPLE + query + "\n") == ("error line 6: bad query\n\n", 1)


@pytest.mark.parametrize(
    "stages, column",
    [
        ("where x = y", "x"),
        ("where 1 = y", "y"),
        ("select name | where age > 1", "age"),
    ],
)
def test_unknown_column(stages, column):
    out = f"error line 6: unknown column {column}\n\n"
    assert run(PEOPLE + f"from people | {stages}\n") == (out, 1)


def test_unknown_column_in_a_table_without_rows():
    out, code = run("table t\na\nend\nfrom t | where b = 1\n")
    assert (out, code) == ("error line 4: unknown column b\n\n", 1)
