import pytest

from test_main import PEOPLE, run

EMPTY = "table e\na, b\nend\n"


@pytest.mark.parametrize(
    "query",
    [
        "from nobody |",
        "from nobody | where x",
        "from people | select x |",
        "from people | select x | order age",
        "from people | where x = 1 | sort",
        "from people | sort x | where age =",
        'from people | where x = 1 | where name = "Bo',
    ],
)
def test_a_malformed_query_is_bad_whatever_else_is_wrong(query):
    assert run(PEOPLE + query + "\n") == ("error line 6: bad query\n\n", 1)


@pytest.mark.parametrize(
    "stages, name",
    [
        ("select x | select y", "x"),
        ("where age > 1 | sort y | select x", "y"),
        ("select name | where age > 1 | select x", "age"),
    ],
)
def test_the_leftmost_stage_with_an_error_is_reported(stages, name):
    out = f"error line 6: unknown column {name}\n\n"
    assert run(PEOPLE + f"from people | {stages}\n") == (out, 1)


@pytest.mark.parametrize(
    "stage, name",
    [
        ("select a, y, x", "y"),
        ("select y, x, y", "y"),
        ("where y = x", "y"),
        ("where 1 = x", "x"),
        ("where y is missing", "y"),
        ("where y is not missing", "y"),
        ("sort a, y desc, x", "y"),
        ("sort y, x, y desc", "y"),
    ],
)
@pytest.mark.parametrize("rows", ["", "1, 2\n", ", \n"])
def test_names_are_checked_from_the_left_with_or_without_rows(stage, name, rows):
    text = f"table t\na, b\n{rows}end\nfrom t | {stage}\n"
    number = text.count("\n")
    assert run(text) == (f"error line {number}: unknown column {name}\n\n", 1)


def test_names_are_checked_after_a_stage_that_leaves_no_rows():
    query = "from people | where age > 99 | sort x\n"
    assert run(PEOPLE + query) == ("error line 6: unknown column x\n\n", 1)


def test_queries_below_an_error_run_as_if_it_were_not_there():
    queries = (
        "from people | sort age | select name\n"
        "from people | where age > 1 | select x\n"
        "from people |\n"
        "from nobody\n"
        "from people\n"
    )
    out = (
        "name\nBo\nAnn\n\n"
        "error line 7: unknown column x\n\n"
        "error line 8: bad query\n\n"
        "error line 9: unknown table nobody\n\n"
        "name,age\nAnn,31\nBo,25\n\n"
    )
    assert run(PEOPLE + queries) == (out, 1)


def test_a_table_may_follow_an_error():
    out, code = run("from e\n" + EMPTY + "from e\n")
    assert (out, code) == ("error line 1: unknown table e\n\na,b\n\n", 1)
