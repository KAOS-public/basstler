"""The `sort` stage."""
import pytest

from test_main import assert_answer, assert_error, run

PETS = "table pets\nid, city, age\n1, Oslo, 9\n2, Rome, 10\n3, Oslo, 2\n4, Rome, 10\nend\n"


def assert_ids(stages, ids):
    text = PETS + f"from pets | {stages} | select id\n"
    assert run(text) == (0, "\n".join(["id", *ids]) + "\n\n")


@pytest.mark.parametrize(
    "stages, ids",
    [
        ("sort age", ["3", "1", "2", "4"]),
        ("sort age desc", ["2", "4", "1", "3"]),
        ("sort city", ["1", "3", "2", "4"]),
        ("sort city desc", ["2", "4", "1", "3"]),
        ("sort city desc, age", ["2", "4", "3", "1"]),
        ("sort city, age desc", ["1", "3", "2", "4"]),
        ("sort city desc, age desc, id desc", ["4", "2", "1", "3"]),
        ("sort age, age desc", ["3", "1", "2", "4"]),
        ("sort age desc, AGE", ["2", "4", "1", "3"]),
        ("sort City, city desc, age", ["3", "1", "2", "4"]),
        ("sort id desc | sort city", ["3", "1", "4", "2"]),
        ("where age > 2 | sort age", ["1", "2", "4"]),
    ],
)
def test_orders(stages, ids):
    assert_ids(stages, ids)


def assert_sorted(cells, order, expected):
    rows = "".join(f"{cell},x\n" for cell in cells)
    text = f"table t\nv, w\n{rows}end\nfrom t | sort {order} | select v\n"
    assert run(text) == (0, "\n".join(["v", *expected]) + "\n\n")


MIXED = ["b", "10", "B", "9", "-1", "a"]


@pytest.mark.parametrize(
    "cells, order, expected",
    [
        (MIXED, "v", ["-1", "9", "10", "B", "a", "b"]),
        (MIXED, "v desc", ["b", "a", "B", "10", "9", "-1"]),
        (["1.0", "0", "01", "-0", "1"], "v", ["0", "0", "1", "1", "1"]),
        (["1.0", "0", "01", "-0", "1"], "v desc", ["1", "1", "1", "0", "0"]),
    ],
)
def test_values(cells, order, expected):
    assert_sorted(cells, order, expected)


@pytest.mark.parametrize(
    "order, expected",
    [("v", ["1", "2", "a", "", ""]), ("v desc", ["a", "2", "1", "", ""])],
)
def test_missing_values_go_last(order, expected):
    assert_sorted(["", "2", "a", "", "1"], order, expected)


def test_rows_missing_the_first_column_follow_the_second():
    text = "table t\na, b\n, 2\n1, 3\n, 1\nend\nfrom t | sort a desc, b\n"
    assert run(text) == (0, "a,b\n1,3\n,1\n,2\n\n")


def test_columns_stay():
    assert_answer("from people | sort age", "name,age", "Bo,25", "Ann,31")


def test_sort_and_desc_are_still_names():
    text = "table sort\nsort, desc\n1, 1\n2, 2\nend\nfrom sort | sort desc desc, sort\n"
    assert run(text) == (0, "sort,desc\n2,2\n1,1\n\n")


@pytest.mark.parametrize(
    "stage",
    [
        "sort",
        "sort desc desc desc",
        "sort age,",
        "sort ,age",
        "sort age name",
        "sort age asc",
        "sort age DESC",
        "sort age desc name",
        "sort 1",
        "SORT age",
    ],
)
def test_bad_sort(stage):
    assert_error(f"from people | {stage}", "bad query")


@pytest.mark.parametrize(
    "query, message",
    [
        ("from people | sort x, y", "unknown column x"),
        ("from people | sort age, age, y desc", "unknown column y"),
        ("from people | select age | sort name", "unknown column name"),
        ("from pets | sort x", "unknown table pets"),
        ("from people | sort x |", "bad query"),
    ],
)
def test_sort_error_priority(query, message):
    assert_error(query, message)
