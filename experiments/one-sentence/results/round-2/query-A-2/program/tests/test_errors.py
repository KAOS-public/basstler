"""Which error is reported, and what a query with an error leaves behind."""

import pytest

from test_main import PEOPLE, run

EMPTY = """table none
a
end
"""


@pytest.mark.parametrize(
    "query",
    [
        "from nobody |",
        "from nobody | where x = y | sort",
        "from people | select nope | where",
        "from people | where nope = 1 | sort age,",
        'from people | sort nope | where name = "Bo',
    ],
)
def test_bad_query_wins_over_unknown_names(query):
    assert run(PEOPLE + query + "\n") == ("error line 6: bad query\n\n", 1)


@pytest.mark.parametrize(
    "query, message",
    [
        ("from nobody | where x = 1", "unknown table nobody"),
        ("from people | select x | select y", "unknown column x"),
        ("from people | where age > 99 | sort x | select y", "unknown column x"),
        ("from people | select age, x, name, y", "unknown column x"),
        ("from people | where x = y", "unknown column x"),
        ("from people | where y > x", "unknown column y"),
        ("from people | sort age, y desc, x", "unknown column y"),
    ],
)
def test_first_error_is_reported(query, message):
    assert run(PEOPLE + query + "\n") == (f"error line 6: {message}\n\n", 1)


@pytest.mark.parametrize(
    "stage",
    [
        "select a, x, y",
        "where x = y",
        "where x is missing",
        "where a = 1 | where x = a",
        "sort a, x, y",
    ],
)
def test_names_are_checked_without_rows(stage):
    out = run(EMPTY + f"from none | {stage}\n")
    assert out == ("error line 4: unknown column x\n\n", 1)


def test_queries_below_an_error_run_as_if_it_were_not_there():
    below = "from people\nfrom people | sort age | select name\n"
    alone, code = run(PEOPLE + below)
    assert code == 0
    failing = "from people | sort age desc | select name | where age = 1\n"
    out = run(PEOPLE + failing + below)
    assert out == ("error line 6: unknown column age\n\n" + alone, 1)
