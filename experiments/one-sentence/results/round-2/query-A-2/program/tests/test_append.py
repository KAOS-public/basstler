"""The stage `append`: the rows of another table below the rows so far."""

import pytest

from test_main import run

TABLES = """table one
a,b
1,2
end
table two
b,c
3,4
end
table turned
B,A
6,5
end
table empty
d,a
end
table twice
x,X
1,2
end
table doubled
a,A
1,2
end
"""
ERROR_LINE = TABLES.count("\n") + 1


def assert_prints(queries, *lines):
    printed = "".join(f"{line}\n" for line in lines)
    assert run(TABLES + queries + "\n") == (printed + "\n", 0)


def test_example():
    assert_prints("from one | append two", "a,b,c", "1,2,", ",3,4")


def test_columns_match_by_name_in_any_letters_and_places():
    assert_prints("from one | append TURNED", "a,b", "1,2", "5,6")


def test_table_without_rows_still_adds_its_columns():
    assert_prints("from one | append empty", "a,b,d", "1,2,")


def test_appending_to_no_rows():
    assert_prints("from empty | append one", "d,a,b", ",1,2")


def test_table_appended_to_itself_keeps_equal_rows():
    assert_prints("from one | append one", "a,b", "1,2", "1,2")


def test_several_appends_and_later_stages():
    assert_prints(
        "from one | append two | append turned | sort b desc",
        "a,b,c",
        "5,6,",
        ",3,4",
        "1,2,",
    )


def test_missing_cells_are_missing_to_later_stages():
    assert_prints(
        "from one | append two | group b: count() as n, count() as m "
        "| append one | where n != 0",
        "b,n,m,a",
        "2,1,1,",
        "3,1,1,",
    )


def test_cells_keep_their_exact_values_and_kinds():
    text = (
        'table t\na\n"007"\nend\n'
        "table u\nb\n1\nend\n"
        "from u | let a = b / 3 | append t | save v\n"
        "from v | where b = 1 | let c = a * 3 | select c\n"
        'from v | where a = "007"\n'
        "from v | where a = 7\n"
    )
    assert run(text) == ("c\n1\n\nb,a\n,007\n\nb,a\n\n", 0)


def test_saved_table_can_be_appended():
    assert_prints(
        "from one | rename a as c | save other\nfrom two | append other",
        "b,c",
        "3,4",
        "2,1",
    )


@pytest.mark.parametrize(
    "query, message",
    [
        ("from one | append Nobody", "unknown table Nobody"),
        ("from one | append twice", "duplicate column X"),
        ("from one | append doubled", "duplicate column A"),
        ("from doubled | append one", "duplicate column A"),
        ("from one | append", "bad query"),
        ("from one | append from", "bad query"),
        ("from one | append two two", "bad query"),
        ("from one | append two, turned", "bad query"),
        ("from one | Append two", "bad query"),
        ("from one | append nobody | nothing", "bad query"),
    ],
)
def test_errors(query, message):
    out = run(TABLES + query + "\n")
    assert out == (f"error line {ERROR_LINE}: {message}\n\n", 1)
