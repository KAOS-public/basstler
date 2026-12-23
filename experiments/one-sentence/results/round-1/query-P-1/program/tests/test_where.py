import pytest
from test_main import PEOPLE, run


def kept(cells, condition):
    """Returns the cells of the one column `v` that satisfy the condition."""
    table = "table t\nv\n" + "".join(f"{cell}\n" for cell in cells) + "end\n"
    out, code = run(f"{table}from t | where {condition}\n")
    assert code == 0
    return out.splitlines()[1:-1]


def test_where_example():
    query = 'from people | where age >= 30 | where name != "Bo"\n'
    assert run(PEOPLE + query) == ("name,age\nAnn,31\n\n", 0)


@pytest.mark.parametrize(
    "sign, expected",
    [
        ("=", ["2"]),
        ("!=", ["1", "3"]),
        ("<", ["1"]),
        ("<=", ["1", "2"]),
        (">", ["3"]),
        (">=", ["2", "3"]),
    ],
)
def test_every_sign(sign, expected):
    assert kept(["1", "2", "3"], f"v {sign} 2") == expected
    assert kept(["1", "2", "3"], f"v{sign}2") == expected


@pytest.mark.parametrize(
    "cells, condition, expected",
    [
        (["3.50", "3.5", "03.500", "3.05"], "v = 3.5", ["3.5", "3.5", "3.5"]),
        (["-2", "-10", "0", "-0.0"], "v < -2", ["-10"]),
        (["-0", "0.0", "1"], "v = 0", ["0", "0"]),
        (["9", "10"], "v > 9", ["10"]),
        (["9007199254740993"], "v = 9007199254740992", []),
        (["0.10000000000000000001"], "v > 0.1", ["0.1"]),
        (["1" * 50 + "2"], "v > " + "1" * 51, ["1" * 50 + "2"]),
        (["Z", "a"], 'v < "a"', ["Z"]),
        (["ab", "b", "a", "é"], 'v > "ab"', ["b", "é"]),
        (["7", "7.0", "x"], 'v = "7"', []),
        (["7", "7.0"], 'v != "7"', ["7", "7"]),
        (["99", "-1", "a", "+1", ".5"], 'v < "!"', ["99", "-1"]),
        (
            ["99", "+1", "1.", ".5", "1e3", "- 1", "١"],
            "v > 100",
            ["+1", "1.", ".5", "1e3", "- 1", "١"],
        ),
        (["a|b", "a"], 'v = "a|b"', ["a|b"]),
        (["a  b", "a b"], 'v = "a  b"', ["a  b"]),
        (["a"], 'v = " a"', []),
        (["a"], 'v < "a "', ["a"]),
        (['say "hi"', "x"], 'v < "x"', ['"say ""hi"""']),
        (["x"], '"from | where" != v', ["x"]),
        (["1", "3"], "2 < v", ["3"]),
        (["1"], '1 < "0"', ["1"]),
        (["1"], '"7" = 7', []),
        (["1", "2"], "v = v", ["1", "2"]),
    ],
)
def test_comparisons(cells, condition, expected):
    assert kept(cells, condition) == expected


def test_two_columns():
    text = "table t\na, b\n2, 10\nx, x\n5, 5.0\nend\nfrom t | where a = b\n"
    assert run(text) == ("a,b\nx,x\n5,5\n\n", 0)


def test_column_named_where():
    text = "table t\nwhere\n1\nend\nfrom t | where where = 1 | select where\n"
    assert run(text) == ("where\n1\n\n", 0)


@pytest.mark.parametrize(
    "condition",
    [
        "",
        "age",
        "age =",
        "= 1",
        "age 1",
        "age == 1",
        "age => 1",
        "age < = 1",
        "age ! = 1",
        "age <> 1",
        "age ! 1",
        "age = 1 2",
        "age = 1 = 1",
        "age = - 2",
        "age = --2",
        "age = +2",
        "age = .5",
        "age = 2.",
        "age = 2 .5",
        "age = 1.2.3",
        "age = 1a",
        "age = 1.5a",
        "age = 1e3",
        "age = -age",
        "age is",
        "age is not",
        "age missing",
        "age not missing",
        "age is 1",
        "age = missing is",
        "age not is missing",
        "age is not not missing",
        "age is missing 1",
        "age is Missing",
        "age IS missing",
        "age is = 1",
        "is missing",
        "ageis missing",
        'name = "Bo',
        'name = Bo"',
        'name = "a"b"',
        "name = 'Bo'",
        "age = from",
        "select = 1",
        "nothing = 1 |",
    ],
)
def test_bad_condition(condition):
    query = f"from people | where {condition}\n"
    assert run(PEOPLE + query) == ("error line 6: bad query\n\n", 1)


@pytest.mark.parametrize(
    "query, column",
    [
        ("from people | where x = y", "x"),
        ("from people | where 1 = y", "y"),
        ("from people | where Bo = NAME", "Bo"),
        ("from people | select name | where age > 1", "age"),
        ('from people | where name = "none" | where z = 1', "z"),
    ],
)
def test_unknown_column(query, column):
    expected = f"error line 6: unknown column {column}\n\n"
    assert run(PEOPLE + query + "\n") == (expected, 1)


def test_unknown_column_without_rows():
    out, code = run("table t\na\nend\nfrom t | where b = 1\n")
    assert (out, code) == ("error line 4: unknown column b\n\n", 1)
