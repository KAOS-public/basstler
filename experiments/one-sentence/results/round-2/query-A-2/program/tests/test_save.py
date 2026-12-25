"""The stage `save`, and tables taking the place of others."""

import pytest

from test_main import PEOPLE, run

ALL_PEOPLE = "name,age\nAnn,31\nBo,25\n\n"


def check(queries, printed):
    assert run(PEOPLE + queries) == (printed, 0)


def test_example():
    check(
        "from people | where age >= 30 | save adults\n"
        "from adults | select name\n",
        "name\nAnn\n\n",
    )


def test_saving_prints_nothing():
    check("from people | save copy\n", "")


def test_from_alone_can_be_saved():
    check("from people | save copy\nfrom copy\n", ALL_PEOPLE)


def test_replaces_the_table_it_reads():
    check("from people | first 1 | save people\nfrom people\n", "name,age\nAnn,31\n\n")


def test_names_in_any_letters_mean_the_same_table():
    check(
        "from people | last 1 | save PEOPLE\nfrom People\n",
        "name,age\nBo,25\n\n",
    )


def test_saved_table_can_be_joined():
    check(
        "from people | rename name as who | save other\n"
        "from people | join other on age = age\n",
        "name,age,who\nAnn,31,Ann\nBo,25,Bo\n\n",
    )


def test_saved_table_stays_when_its_source_is_replaced():
    text = (
        "from people | save copy\n"
        "from people | first 0 | save people\n"
        "table people\nx\n1\nend\n"
        "from copy\n"
    )
    check(text, ALL_PEOPLE)


def test_input_table_replaces_a_saved_one():
    check("from people | save t\ntable T\na\n1\nend\nfrom t\n", "a\n1\n\n")


def test_values_are_kept_exactly():
    check(
        "from people | let third = age / 3 | save t\n"
        "from t | let back = third * 3 | select back\n",
        "back\n31\n25\n\n",
    )


def test_quoted_cells_stay_texts():
    text = (
        'table t\na\n"007"\nend\n'
        "from t | save u\n"
        "from u | where a = 7\n"
        'from u | where a = "007"\n'
    )
    assert run(text) == ("a\n\na\n007\n\n", 0)


def test_columns_of_the_same_name_can_be_saved():
    text = "table t\nA,a\n1,2\nend\nfrom t | save u\nfrom u\n"
    assert run(text) == ("A,a\n1,2\n\n", 0)


def test_save_is_still_a_name():
    check("from people | save save\nfrom save | save save\nfrom save\n", ALL_PEOPLE)


BAD_QUERIES = [
    "from people | save",
    "from people | save 1x",
    "from people | save from",
    "from people | save a b",
    "from people | save a |",
    "from people | save a | select name",
    "from people | save a | save b",
    "from nobody | save a | select name",
    "from people save a",
    "from people | Save a",
    "save a",
]


@pytest.mark.parametrize("query", BAD_QUERIES)
def test_bad_query(query):
    out = run(PEOPLE + query + "\nfrom a\n")
    expected = "error line 6: bad query\n\nerror line 7: unknown table a\n\n"
    assert out == (expected, 1)


FAILING_QUERIES = [
    ("from nobody | save people", "unknown table nobody"),
    ("from people | select x | save people", "unknown column x"),
    ("from people | let age = 1 | save people", "duplicate column age"),
]


@pytest.mark.parametrize("query, message", FAILING_QUERIES)
def test_failed_query_saves_nothing(query, message):
    out = run(PEOPLE + query + "\nfrom people\n")
    assert out == (f"error line 6: {message}\n\n" + ALL_PEOPLE, 1)
