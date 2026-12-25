"""Tests of the stage `append`."""

import pytest

from test_join import answer, assert_fails
from test_let import printed
from test_main import run

TABLES = (
    "table january\nday, amount\n2, 5\n1, 7\nend\n"
    "table february\nAmount, DAY, note\n9, 3, late\n5, 2, \nend\n"
)


def test_example():
    tables = "table a\na, b\n1, 2\nend\ntable b\nb, c\n3, 4\nend\n"
    result = answer("from a | append b", tables)
    assert result == printed("a,b,c", "1,2,", ",3,4")


def test_columns_belong_together_by_name_in_any_letters_and_places():
    result = answer("from january | append February | sort day", TABLES)
    assert result == printed(
        "day,amount,note", "1,7,", "2,5,", "2,5,", "3,9,late"
    )


def test_a_table_can_be_appended_to_itself():
    result = answer("from january | append january | append january", TABLES)
    assert result == printed("day,amount", *["2,5", "1,7"] * 3)


def test_the_tables_stay_as_they_were():
    result = run(
        TABLES + "from january | append february | save all\n"
        "from january\nfrom february\n"
    )
    assert result == ("day,amount\n2,5\n1,7\n\nAmount,DAY,note\n9,3,late\n5,2,\n\n", 0)


def test_columns_are_those_of_the_rows_so_far():
    result = answer("from january | rename day as d | select d | append january", TABLES)
    assert result == printed("d,day,amount", "2,,", "1,,", ",2,5", ",1,7")


def test_tables_without_rows_still_add_their_columns():
    tables = TABLES + "table none\nx, day\nend\n"
    result = answer("from january | first 1 | append none", tables)
    assert result == printed("day,amount,x", "2,5,")
    result = answer("from none | append january | first 1", tables)
    assert result == printed("x,day,amount", ",2,5")


def test_added_cells_are_missing():
    query = "from january | append february | where note is missing | select day"
    assert answer(query, TABLES) == printed("day", "2", "1", "2")


def test_pivoted_columns_belong_together_by_name():
    tables = "table t\nk, v\n1.0, 3\nend\ntable u\nk, v\n1, 4\n2, 5\nend\n"
    result = run(
        tables + "from u | pivot k: sum(v) | save p\n"
        "from t | pivot k: sum(v) | append p\n"
    )
    assert result == printed("1,2", "3,", "4,5")


@pytest.mark.parametrize(
    "header, other, name",
    [
        ("a", "a, A", "A"),
        ("a", "b, B", "B"),
        ("a, A", "a", "A"),
        ("a, A", "a, a", "A"),
        ("x, X", "c, c", "X"),
    ],
)
def test_a_name_twice_in_a_table_is_a_duplicate_column(header, other, name):
    tables = f"table l\n{header}\nend\ntable r\n{other}\nend\n"
    assert_fails(f"duplicate column {name}", "from l | append r", tables)


@pytest.mark.parametrize(
    "stages, error",
    [
        ("append march", "unknown table march"),
        ("select x | append march", "unknown column x"),
        ("append march | select x", "unknown table march"),
    ],
)
def test_unknown_names(stages, error):
    assert_fails(error, f"from january | {stages}", TABLES)


@pytest.mark.parametrize(
    "wrong_append",
    [
        "append",
        "append 1",
        'append "february"',
        "append from",
        "append february january",
        "append february, january",
        "Append february",
    ],
)
def test_bad_query(wrong_append):
    assert_fails("bad query", f"from nobody | {wrong_append}", TABLES)
