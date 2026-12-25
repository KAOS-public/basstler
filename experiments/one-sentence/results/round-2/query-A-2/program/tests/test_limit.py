"""The stages `first` and `last`."""

import pytest

from test_main import run

PEOPLE = """table people
name,city,age
Ann,Rome,31
Bo,Oslo,25
Cy,Rome,40
Di,,50
Ed,Oslo,26
Fay,Rome,20
Gil,,19
end
"""

ROWS = PEOPLE.splitlines()[2:-1]


def check(stages, *names):
    """Expects the whole rows of these people, in this order."""
    rows = {row.split(",")[0]: row for row in ROWS}
    printed = "".join(f"{line}\n" for line in ["name,city,age", *map(rows.get, names)])
    assert run(PEOPLE + f"from people | {stages}\n") == (printed + "\n", 0)


def check_error(query, message):
    assert run(PEOPLE + query + "\n") == (f"error line 11: {message}\n\n", 1)


ALL = ["Ann", "Bo", "Cy", "Di", "Ed", "Fay", "Gil"]


@pytest.mark.parametrize(
    "stages, names",
    [
        ("first 2", ["Ann", "Bo"]),
        ("last 2", ["Fay", "Gil"]),
        ("first 0", []),
        ("last 0", []),
        ("first 0 by city", []),
        ("last 0 by city", []),
        ("first 007", ALL),
        ("last 100", ALL),
        ("first " + "9" * 5000, ALL),
        ("last " + "9" * 5000 + " by city", ALL),
        ("first 1 by city", ["Ann", "Bo", "Di"]),
        ("last 1 by city", ["Ed", "Fay", "Gil"]),
        ("first 2 by city", ["Ann", "Bo", "Cy", "Di", "Ed", "Gil"]),
        ("first 1 by city, age", ALL),
        ("first 1 by city, CITY", ["Ann", "Bo", "Di"]),
    ],
)
def test_rows_kept(stages, names):
    check(stages, *names)


def test_example():
    check("sort age desc | first 2 by city", "Di", "Cy", "Ann", "Ed", "Bo", "Gil")


def test_equal_numbers_written_differently_count_together():
    source = "table t\nv\n1\n1.0\n2\nend\nfrom t | first 1 by v\n"
    assert run(source) == ("v\n1\n2\n\n", 0)


@pytest.mark.parametrize(
    "stage",
    [
        "first",
        "last",
        "first -1",
        "first -0",
        "first 1.5",
        "last 1.0",
        "first n",
        'first "1"',
        "first ²",
        "first 1 2",
        "first 1 by",
        "first 1 by city,",
        "first 1 city",
        "first by city",
    ],
)
def test_bad_query(stage):
    check_error(f"from people | {stage}", "bad query")


def test_bad_query_wins_over_unknown_table():
    check_error("from nobody | first -1", "bad query")


@pytest.mark.parametrize("stage", ["first 0 by town", "last 1 by city, town"])
def test_unknown_column(stage):
    check_error(f"from people | {stage}", "unknown column town")
