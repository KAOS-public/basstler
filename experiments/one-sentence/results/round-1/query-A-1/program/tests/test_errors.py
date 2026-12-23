"""How errors are found and what they leave behind."""
import pytest

from test_main import run

PEOPLE = "table people\nname, age\nAnn, 31\nBo, 25\nend\n"
EMPTY = "table none\nname, age\nend\n"


def assert_only_error(table, query, message):
    line = len(table.splitlines()) + 1
    expected = f"error line {line}: {message}\n\n"
    assert run(table + query + "\n") == (1, expected)


@pytest.mark.parametrize(
    "query",
    [
        "from pets | select",
        "from people | select x | pick y",
        "from people | where x = 1 | sort y,",
        "from people | sort x | where age >",
    ],
)
def test_malformed_query_is_bad_whatever_else_is_wrong(query):
    assert_only_error(PEOPLE, query, "bad query")


@pytest.mark.parametrize("table", [PEOPLE, EMPTY])
@pytest.mark.parametrize(
    "stages, name",
    [
        ("select age, x, y", "x"),
        ("sort age, x desc, y", "x"),
        ("where x = y", "x"),
        ("where y = x", "y"),
        ("where 1 < x", "x"),
        ("where x is missing", "x"),
        ('where "" = x', "x"),
        ("select x | sort y", "x"),
        ("where age > 99 | select y | select x", "y"),
    ],
)
def test_first_unknown_name_is_reported_with_or_without_rows(table, stages, name):
    source = table.split()[1]
    query = f"from {source} | {stages}"
    assert_only_error(table, query, f"unknown column {name}")


def test_queries_below_an_error_run_as_if_it_were_not_there():
    good = "from people\n"
    failing = "from people | sort age | where age > 30 | select x\n"
    answer = "name,age\nAnn,31\nBo,25\n\n"
    error = "error line 7: unknown column x\n\n"
    assert run(PEOPLE + good + failing + good) == (1, answer + error + answer)


def test_each_error_has_its_own_line_and_the_exit_code_remembers():
    queries = "from pets\nfrom\nfrom people | select age\n"
    expected = (
        "error line 6: unknown table pets\n\n"
        "error line 7: bad query\n\n"
        "age\n31\n25\n\n"
    )
    assert run(PEOPLE + queries) == (1, expected)
