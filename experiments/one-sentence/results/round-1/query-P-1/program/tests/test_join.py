import pytest
from test_main import run

PEOPLE = "table people\nname, city\nAnn, Rome\nBo, Oslo\nCy, Paris\nend\n"
TOWNS = (
    "table towns\ncountry, town, size\nItaly, Rome, 3\nNorway, Oslo, 1\nend\n"
)
TABLES = PEOPLE + TOWNS
ERROR_LINE = len(TABLES.splitlines()) + 1


def answer(query, tables=TABLES):
    out, code = run(f"{tables}{query}\n")
    assert code == 0
    return out


def assert_error(query, complaint, tables=TABLES, line=ERROR_LINE):
    out = run(f"{tables}{query}\n")
    assert out == (f"error line {line}: {complaint}\n\n", 1)


def test_example_drops_rows_without_partner():
    assert answer("from people | join towns on city = town") == (
        "name,city,country,size\nAnn,Rome,Italy,3\nBo,Oslo,Norway,1\n\n"
    )


def test_rows_follow_left_order_then_right_order():
    tables = "table l\na, k\n1, x\n2, y\n3, x\nend\n"
    tables += "table r\nk2, b\nx, p\ny, q\nx, r\nend\n"
    assert answer("from l | join r on k = k2", tables) == (
        "a,k,b\n1,x,p\n1,x,r\n2,y,q\n3,x,p\n3,x,r\n\n"
    )


def test_missing_values_have_no_partner():
    tables = "table l\na, k\n1,\nend\ntable r\nj, b\n, 2\nend\n"
    assert answer("from l | join r on k = j", tables) == "a,k,b\n\n"


def test_values_are_compared_as_in_where():
    tables = "table l\nk\n1.0\n1.001\nAbc\nend\n"
    tables += "table r\nj, b\n01, one\nabc, small\n1.002, near\nend\n"
    assert answer("from l | join r on k = j", tables) == "k,b\n1,one\n\n"


def test_names_ignore_capitals_and_keep_their_spelling():
    query = "from PEOPLE | join Towns on CITY = Town | select SIZE, Name"
    assert answer(query) == "size,name\n3,Ann\n1,Bo\n\n"


def test_table_can_be_joined_with_itself():
    tables = "table t\na\n1\n2\nend\n"
    assert answer("from t | join t on a = a", tables) == "a\n1\n2\n\n"


def test_later_stages_and_joins_see_the_new_columns():
    query = (
        "from people | join towns on city = town"
        " | join towns on country = country"
    )
    assert_error(query, "duplicate column size")
    query = "from people | join towns on city = town | where size > 2"
    assert answer(query) == "name,city,country,size\nAnn,Rome,Italy,3\n\n"


def test_words_of_the_stage_can_name_tables_and_columns():
    tables = "table on\non\n1\nend\ntable join\njoin, as\n1, 2\nend\n"
    out = answer("from on | join join on on = join", tables)
    assert out == "on,as\n1,2\n\n"


@pytest.mark.parametrize(
    "query, complaint",
    [
        ("from people | join Nowhere on x = y", "unknown table Nowhere"),
        ("from people | join towns on X = y", "unknown column X"),
        ("from people | join towns on city = Y", "unknown column Y"),
        ("from people | join towns on town = city", "unknown column town"),
        ("from people | join towns on city = name", "unknown column name"),
        ("from nobody | join nowhere on x = y", "unknown table nobody"),
        ("from people | select x | join no on x = y", "unknown column x"),
    ],
)
def test_names_are_looked_up_in_the_order_written(query, complaint):
    assert_error(query, complaint)


def test_column_in_both_tables_is_a_duplicate():
    tables = "table l\nk, V\n1, 2\nend\ntable r\nj, v\n1, 3\nend\n"
    assert_error("from l | join r on k = j", "duplicate column v", tables, 9)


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
        "join towns on city == town",
        "join towns on city = town extra",
        'join towns on city = "Rome"',
        "join towns on 1 = town",
        "join from on city = town",
        "join towns on (city) = town",
    ],
)
def test_bad_join(stage):
    assert_error(f"from nobody | {stage}", "bad query")
