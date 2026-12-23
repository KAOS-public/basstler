import pytest
from test_main import run

MONTHS = (
    "table january\nday, sales\n2, 20\n1, 10\nend\n"
    "table february\nSales, Day, note\n30, 3, new\nend\n"
)
ERROR_LINE = len(MONTHS.splitlines()) + 1


def answer(query, tables=MONTHS):
    out, code = run(f"{tables}{query}\n")
    assert code == 0, out
    return out


def assert_error(query, complaint, tables=MONTHS, line=ERROR_LINE):
    out = run(f"{tables}{query}\n")
    assert out == (f"error line {line}: {complaint}\n\n", 1)


def test_example():
    tables = "table t\na, b\n1, 2\nend\ntable u\nb, c\n3, 4\nend\n"
    assert answer("from t | append u", tables) == "a,b,c\n1,2,\n,3,4\n\n"


def test_columns_are_matched_by_name_and_keep_the_first_spelling():
    out = answer("from january | append february | sort day")
    assert out == "day,sales,note\n1,10,\n2,20,\n3,30,new\n\n"


def test_new_columns_follow_in_the_order_of_the_named_table():
    tables = "table t\na\n1\nend\ntable u\nz, A, b\n2, 3, 4\nend\n"
    assert answer("from t | append u", tables) == "a,z,b\n1,,\n3,2,4\n\n"


def test_added_cells_are_missing():
    query = "from january | append february | where note is missing"
    assert answer(query) == "day,sales,note\n2,20,\n1,10,\n\n"


def test_equal_rows_are_kept_when_appended_to_itself():
    out = answer("from january | append JANUARY")
    assert out == "day,sales\n2,20\n1,10\n2,20\n1,10\n\n"


def test_stored_tables_stay_unchanged():
    queries = "from january | append february | save all\nfrom january"
    assert answer(queries) == "day,sales\n2,20\n1,10\n\n"


@pytest.mark.parametrize(
    "tables, rows",
    [
        ("table t\na\nend\ntable u\nb\n1\nend\n", "a,b\n,1\n"),
        ("table t\na\n1\nend\ntable u\nb\nend\n", "a,b\n1,\n"),
    ],
)
def test_tables_without_rows_still_give_columns(tables, rows):
    assert answer("from t | append u", tables) == f"{rows}\n"


def test_values_keep_their_kind_and_exact_value():
    tables = 'table t\na\n1.001\nend\ntable u\na\n"1.001"\nend\n'
    out = answer("from t | append u | where a = 1.001", tables)
    assert out == "a\n1\n\n"


def test_pivoted_names_stay_as_they_are():
    tables = 'table t\nk\n"007"\nend\ntable u\nx\n1\nend\n'
    queries = "from t | pivot k: count() | save p\nfrom u | append p"
    assert answer(queries, tables) == "x,007\n1,\n,1\n\n"


def test_unknown_table():
    assert_error("from january | append March", "unknown table March")
    assert_error("from nobody | append march", "unknown table nobody")


@pytest.mark.parametrize(
    "first, second, name",
    [
        ("b, B", "c", "B"),
        ("c", "b, B", "B"),
        ("b", "B, b", "b"),
        ("b, B", "b, b", "B"),
    ],
)
def test_repeated_names_are_never_merged_away(first, second, name):
    tables = f"table t\n{first}\nend\ntable u\n{second}\nend\n"
    line = len(tables.splitlines()) + 1
    complaint = f"duplicate column {name}"
    assert_error("from t | append u", complaint, tables, line)


@pytest.mark.parametrize(
    "written",
    [
        "append",
        "append from",
        "append 1",
        'append "january"',
        "append january february",
        "append january, february",
        "Append january",
    ],
)
def test_bad_append(written):
    assert_error(f"from nobody | {written}", "bad query")
