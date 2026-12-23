"""The `join` stage: the columns of another table, matched on one column each."""
import pytest

from test_main import run

PEOPLE = "table people\nname, city\nAnn, Rome\nBo, Oslo\nCy, Bonn\nDi,\nend\n"
TOWNS = (
    "table Towns\ncountry, Town, size\n"
    "Norway, Oslo, 7\nItaly, Rome, 28\nNowhere,, 0\nUSA, Rome, 1\nend\n"
)
TABLES = PEOPLE + TOWNS
QUERY_LINE = len(TABLES.splitlines()) + 1


def assert_answer(query, *lines, tables=TABLES):
    assert run(tables + query + "\n") == (0, "\n".join(lines) + "\n\n")


def assert_error(query, message, tables=TABLES):
    line = len(tables.splitlines()) + 1
    assert run(tables + query + "\n") == (1, f"error line {line}: {message}\n\n")


def test_partners_follow_row_order_then_named_table_order():
    assert_answer(
        "from people | join towns on city = town",
        "name,city,country,size",
        "Ann,Rome,Italy,28",
        "Ann,Rome,USA,1",
        "Bo,Oslo,Norway,7",
    )


def test_names_in_any_letters_and_later_stages():
    assert_answer(
        "from PEOPLE | join TOWNS on CITY = TOWN | where size > 5 | select Country",
        "country",
        "Italy",
        "Norway",
    )


@pytest.mark.parametrize(
    "left, right, rows",
    [
        ("1", "1.0", ["1,x"]),
        ("a", "a", ["a,x"]),
        ("a", "A", []),
        ("1", "one", []),
        ("", "", []),
    ],
)
def test_partners_are_those_that_compare_equal(left, right, rows):
    tables = f"table l\nk, p\n{left}, 0\nend\ntable r\nj, v\n{right}, x\nend\n"
    query = "from l | select k | join r on k = j"
    assert_answer(query, "k,v", *rows, tables=tables)


def test_same_column_name_on_both_sides():
    tables = "table a\nk, x\n1, 2\nend\ntable b\ny, k\n3, 1\nend\n"
    assert_answer("from a | join b on k = k", "k,x,y", "1,2,3", tables=tables)


def test_joins_chain_and_may_use_added_columns():
    tables = "table a\nk\n1\nend\ntable b\nj, m\n2, 3\nend\ntable c\nn, z\n3, 4\nend\n"
    query = "from a | let l = k + 1 | join b on l = j | join c on m = n"
    assert_answer(query, "k,l,m,z", "1,2,3,4", tables=tables)


@pytest.mark.parametrize(
    "query, message",
    [
        ("from people | join pets on x = y", "unknown table pets"),
        ("from people | join towns on x = y", "unknown column x"),
        ("from people | join towns on city = y", "unknown column y"),
        ("from people | join towns on town = town", "unknown column town"),
        ("from people | join towns on city = city", "unknown column city"),
        ("from pets | join cats on x = y", "unknown table pets"),
        ("from people | select x | join pets on a = b", "unknown column x"),
        ("from people | join pets on a = b | pick", "bad query"),
    ],
)
def test_error_priority(query, message):
    assert_error(query, message)


def test_names_are_looked_up_without_rows():
    tables = "table a\nk\nend\ntable b\nj\nend\n"
    assert_error("from a | join b on k = x", "unknown column x", tables=tables)


def test_column_in_both_tables_is_a_duplicate():
    tables = "table a\nk, V\nend\ntable b\nj, v\nend\n"
    assert_error("from a | join b on k = j", "duplicate column v", tables=tables)


@pytest.mark.parametrize(
    "stage",
    [
        "join",
        "join towns",
        "join towns on",
        "join towns on city",
        "join towns on city =",
        "join towns city = town",
        "join towns ON city = town",
        "join towns on city != town",
        "join towns on city = town town",
        'join towns on city = "Rome"',
        "join towns on 1 = town",
        "join towns on city + 1 = town",
        "join select on city = town",
    ],
)
def test_bad_join(stage):
    assert_error(f"from people | {stage}", "bad query")


def test_query_line_number():
    expected = f"error line {QUERY_LINE}: unknown table x\n\n"
    assert run(TABLES + "from x\n") == (1, expected)


def test_table_must_be_defined_above_the_query():
    text = "table a\nk\nend\nfrom a | join b on k = k\ntable b\nk\nend\n"
    assert run(text) == (1, "error line 4: unknown table b\n\n")
