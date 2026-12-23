import pytest

from test_main import assert_answer, assert_error, run


def table_of(*cells):
    return "table t\nv\n" + "".join(f"{cell}\n" for cell in cells) + "end\n"


def assert_kept(cells, condition, kept):
    text = table_of(*cells) + f"from t | where {condition}\n"
    assert run(text) == (0, "\n".join(["v", *kept]) + "\n\n")


def test_example():
    query = 'from people | where age >= 30 | where name != "Bo"'
    assert_answer(query, "name,age", "Ann,31")


@pytest.mark.parametrize(
    "sign, kept",
    [
        ("=", ["2"]),
        ("!=", ["1", "3"]),
        ("<", ["1"]),
        ("<=", ["1", "2"]),
        (">", ["3"]),
        (">=", ["2", "3"]),
    ],
)
def test_signs(sign, kept):
    assert_kept(["1", "2", "3"], f"v {sign} 2", kept)


@pytest.mark.parametrize(
    "cells, condition, kept",
    [
        (["3.50", "3.05"], "v = 3.5", ["3.5"]),
        (["007", "-0", "-2"], "v = 7", ["7"]),
        (["007", "-0", "-2"], "v = 0", ["0"]),
        (["-10", "-2", "9", "10"], "v < -2", ["-10"]),
        (["9", "10"], "v > 9", ["10"]),
        (["9", "10"], 'v < "9"', ["9", "10"]),
        (["10000000000000000001"], "v = 10000000000000000000", []),
        (["Z", "a", "b"], 'v < "a"', ["Z"]),
        (["ab", "b", "a"], 'v <= "ab"', ["ab", "a"]),
        (["7"], 'v = "7"', []),
        (["7"], 'v != "7"', ["7"]),
        (["999", "x"], 'v < "!"', ["999"]),
        (["+1", ".5", "1.", "1e3", "- 2", "٣"], "v > 999999", None),
        (["a|b", "a", "b"], 'v = "a|b"', ["a|b"]),
        (["a  b", "a b"], 'v = "a  b"', ["a  b"]),
        (["a"], 'v = " a"', []),
        (["a"], 'v < "a "', ["a"]),
        (["1", "2"], "2 = v", ["2"]),
        (["1", "2"], "v = v", ["1", "2"]),
        (["1", "2"], '1 < "0"', ["1", "2"]),
        (["1", "2"], "1>2", []),
    ],
)
def test_comparisons(cells, condition, kept):
    assert_kept(cells, condition, cells if kept is None else kept)


def test_quoted_text_at_the_end_of_a_line_and_before_a_stage():
    query = 'from people|where name="Bo"|select age'
    assert_answer(query, "age", "25")


def test_where_is_still_a_name():
    text = "table where\nwhere\n1\nend\nfrom where | where where = 1\n"
    assert run(text) == (0, "where\n1\n\n")


@pytest.mark.parametrize(
    "condition",
    [
        "",
        "age",
        "age =",
        "= 1",
        "age 1",
        "age == 1",
        "age < = 1",
        "age ! 1",
        "age => 1",
        "age <> 1",
        "age = - 1",
        "age = +1",
        "age = .5",
        "age = 1.",
        "age = 1a",
        "age = 1.2.3",
        'age = "a',
        'age = "a"b"',
        "age = 'a'",
        "age = select",
        "age = 1 2",
        "age = 1 = 1",
    ],
)
def test_bad_where(condition):
    assert_error(f"from people | where {condition}", "bad query")


@pytest.mark.parametrize(
    "query, message",
    [
        ("from people | where x = y", "unknown column x"),
        ("from people | where 1 = y", "unknown column y"),
        ("from people | select age | where name = 1", "unknown column name"),
        ("from pets | where x = 1", "unknown table pets"),
        ("from people | where x = 1 |", "bad query"),
    ],
)
def test_where_error_priority(query, message):
    assert_error(query, message)


def test_unknown_column_in_table_without_rows():
    text = table_of() + "from t | where x = 1\n"
    assert run(text) == (1, "error line 4: unknown column x\n\n")
