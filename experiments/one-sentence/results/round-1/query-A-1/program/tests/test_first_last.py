"""The `first` and `last` stages."""
import pytest

from test_main import assert_error, run

PEOPLE = (
    "table people\nid, city, job, age\n"
    "1, Oslo, cook, 30\n2, Rome, cook, 50\n3, , cook, 20\n4, Oslo, smith, 60\n"
    "5, Oslo, cook, 40\n6, , cook, 70\n7, Rome, cook, 10\n8, , smith, 5\nend\n"
)
ALL = ["1", "2", "3", "4", "5", "6", "7", "8"]


def assert_ids(stages, ids):
    text = PEOPLE + f"from people | {stages} | select id\n"
    assert run(text) == (0, "\n".join(["id", *ids]) + "\n\n")


@pytest.mark.parametrize(
    "stages, ids",
    [
        ("first 3", ["1", "2", "3"]),
        ("last 3", ["6", "7", "8"]),
        ("first 0", []),
        ("last 0", []),
        ("first 007", ALL[:7]),
        ("first 8", ALL),
        ("last 9", ALL),
        ("first " + "9" * 5000, ALL),
        ("last " + "9" * 5000, ALL),
        ("first 1 by city", ["1", "2", "3"]),
        ("last 1 by city", ["5", "7", "8"]),
        ("first 2 by city", ["1", "2", "3", "4", "6", "7"]),
        ("last 2 by city", ["2", "4", "5", "6", "7", "8"]),
        ("first 0 by city", []),
        ("last 0 by city", []),
        ("last 9 by city", ALL),
        ("first 1 by city, job", ["1", "2", "3", "4", "8"]),
        ("last 1 by job,city", ["4", "5", "6", "7", "8"]),
        ("first 1 by city, CITY", ["1", "2", "3"]),
        ("sort age desc | first 2 by city", ["6", "4", "2", "5", "3", "7"]),
        ("first 5 | last 2", ["4", "5"]),
    ],
)
def test_kept_rows(stages, ids):
    assert_ids(stages, ids)


@pytest.mark.parametrize("stage", ["first 1", "last 1 by v"])
def test_all_columns_stay(stage):
    text = f"table t\nv, w\n1, a\nend\nfrom t | {stage}\n"
    assert run(text) == (0, "v,w\n1,a\n\n")


def test_equal_numbers_count_together():
    text = "table t\nv\n1\n1.0\n01\nend\nfrom t | first 1 by v\n"
    assert run(text) == (0, "v\n1\n\n")


def test_the_words_are_still_names():
    text = "table first\nlast, by\n1, 2\n3, 2\nend\nfrom first | last 1 by by, by\n"
    assert run(text) == (0, "last,by\n3,2\n\n")


@pytest.mark.parametrize("word", ["first", "last"])
@pytest.mark.parametrize(
    "rest",
    [
        "",
        "-1",
        "-0",
        "1.5",
        "1.0",
        "+1",
        "- 1",
        "1 + 1",
        "(1)",
        '"1"',
        "n",
        "\u0663",
        "\u00b2",
        "1 2",
        "1 by",
        "1 by age,",
        "1 by 2",
        "1 age",
        "1 BY age",
        "by age",
    ],
)
def test_bad_query(word, rest):
    assert_error(f"from people | {word} {rest}", "bad query")


@pytest.mark.parametrize(
    "query, message",
    [
        ("from people | first 1 by x, y", "unknown column x"),
        ("from people | first 0 | last 0 by x", "unknown column x"),
        ("from people | select age | last 1 by name", "unknown column name"),
        ("from pets | first 1 by x", "unknown table pets"),
        ("from people | first 1 by x |", "bad query"),
    ],
)
def test_error_priority(query, message):
    assert_error(query, message)
