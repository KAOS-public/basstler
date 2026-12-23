"""The `append` stage: the rows of another table below the rows so far."""
from functools import partial

import pytest

import test_join

TABLES = (
    "table january\nday, sales\n2, 20\n1, 10\nend\n"
    "table february\nSales, note, Day\n30, late, 3\n10,, 1\nend\n"
)


assert_answer = partial(test_join.assert_answer, tables=TABLES)
assert_error = partial(test_join.assert_error, tables=TABLES)


def test_example():
    tables = "table x\na,b\n1,2\nend\ntable y\nb,c\n3,4\nend\n"
    assert_answer("from x | append y", "a,b,c", "1,2,", ",3,4", tables=tables)


def test_columns_match_by_name_and_later_stages_run():
    assert_answer(
        "from january | append FEBRUARY | sort day",
        "day,sales,note",
        "1,10,",
        "1,10,",
        "2,20,",
        "3,30,late",
    )


def test_new_columns_follow_in_the_order_of_the_named_table():
    tables = "table a\nk\n1\nend\ntable b\nz, k, y\n2, 3, 4\nend\n"
    assert_answer("from a | append b", "k,z,y", "1,,", "3,2,4", tables=tables)


def test_table_appended_to_itself_keeps_equal_rows():
    assert_answer(
        "from january | append january",
        "day,sales",
        "2,20",
        "1,10",
        "2,20",
        "1,10",
    )


def test_earlier_stages_shape_the_rows_so_far():
    assert_answer(
        "from january | select sales | first 1 | append january",
        "sales,day",
        "20,",
        "20,2",
        "10,1",
    )


def test_appends_chain_and_use_saved_tables():
    queries = "from january | first 1 | save one\nfrom one | append one | append one"
    assert_answer(queries, "day,sales", "2,20", "2,20", "2,20")


@pytest.mark.parametrize(
    "first, second, rows",
    [("where k > 9", "b", ["2"]), ("select k", "none", ["1"])],
)
def test_side_without_rows(first, second, rows):
    tables = "table a\nk\n1\nend\ntable b\nk\n2\nend\ntable none\nk\nend\n"
    query = f"from a | {first} | append {second}"
    assert_answer(query, "k", *rows, tables=tables)


def test_unknown_table():
    assert_error("from january | append march", "unknown table march")


def test_bad_query_comes_before_unknown_table():
    assert_error("from january | append march | pick", "bad query")


@pytest.mark.parametrize(
    "stage",
    ["append", "append 1", "append from", 'append "january"', "append january x",
     "append january, february", "Append january"],
)
def test_bad_append(stage):
    assert_error(f"from january | {stage}", "bad query")


@pytest.mark.parametrize("source", ["a", "b", "c"])
def test_column_used_twice_in_either_table(source):
    tables = (
        "table a\nv, V\n1, 2\nend\ntable b\nv\n3\nend\ntable c\nk\n4\nend\n"
    )
    other = "b" if source == "a" else "a"
    query = f"from {source} | append {other}"
    assert_error(query, "duplicate column V", tables=tables)


def test_append_is_still_a_column_name():
    tables = "table t\nappend\n1\nend\n"
    query = "from t | select append | append t"
    assert_answer(query, "append", "1", "1", tables=tables)
