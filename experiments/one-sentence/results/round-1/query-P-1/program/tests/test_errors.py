import sys

import pytest
from test_main import MAIN, PEOPLE, run

sys.path.insert(0, str(MAIN.parent))

from tables import Table  # noqa: E402

EMPTY = "table t\na\nend\n"


@pytest.mark.parametrize(
    "query",
    [
        "from nobody |",
        "from nobody | select x | where",
        "from people | select x | sort",
        "from people | where x = 1 | nothing",
        'from people | sort x | where name = "',
    ],
)
def test_bad_query_comes_before_any_other_error(query):
    assert run(PEOPLE + query + "\n") == ("error line 6: bad query\n\n", 1)


@pytest.mark.parametrize(
    "stages, name",
    [
        ("select a, x, y", "x"),
        ("where x = y", "x"),
        ("where y is missing", "y"),
        ("sort a, y desc, x", "y"),
        ("where x = 1 | select y", "x"),
        ("sort a | select y | sort x", "y"),
    ],
)
def test_first_unknown_name_is_reported_without_rows(stages, name):
    expected = f"error line 4: unknown column {name}\n\n"
    assert run(f"{EMPTY}from t | {stages}\n") == (expected, 1)


def test_queries_below_an_error_run_as_if_it_were_not_there():
    good = "from people | sort age | select name\n"
    alone, _ = run(PEOPLE + good)
    failing = [
        "from people | sort age desc | select name | where age = 1",
        "from people | select name |",
        "from nobody",
    ]
    out, code = run(PEOPLE + "\n".join(failing) + "\n" + good)
    errors = (
        "error line 6: unknown column age\n\n"
        "error line 7: bad query\n\n"
        "error line 8: unknown table nobody\n\n"
    )
    assert (out, code) == (errors + alone, 1)


def recording_reader(column, reads):
    """Returns a reader of one column that notes which cells it was asked."""

    def read(row):
        reads.append(row[column])
        return row[column]

    return read


def test_sort_reads_values_row_by_row_from_left_to_right():
    table = Table(["a", "b"], [["a1", "b1"], ["a2", "b2"], ["a3", "b3"]])
    reads = []
    orders = [(recording_reader(c, reads), True) for c in (1, 0)]
    table.sort(orders)
    assert reads == ["b1", "a1", "b2", "a2", "b3", "a3"]
