"""Tests of the stage `join`."""

import pytest

from test_let import failed, printed
from test_main import run

TABLES = (
    "table people\nname, city\nAnn, Rome\nBo, Oslo\nCy, Paris\nDi, \nend\n"
    "table towns\ncountry, town, size\n"
    "Italy, Rome, 3\nNorway, Oslo, 1\nLazio, Rome, 2\nNowhere, , 9\nend\n"
)


def answer(query, tables=TABLES):
    return run(f"{tables}{query}\n")


def assert_fails(message, query, tables=TABLES):
    assert answer(query, tables) == failed(message, tables)


def test_partners_follow_the_order_of_both_tables():
    result = answer("from people | join towns on city = town")
    assert result == printed(
        "name,city,country,size",
        "Ann,Rome,Italy,3",
        "Ann,Rome,Lazio,2",
        "Bo,Oslo,Norway,1",
    )


def test_later_stages_see_the_added_columns():
    query = "from people | join towns on city = town | where size > 1 | select country"
    assert answer(query) == printed("country", "Italy", "Lazio")


@pytest.mark.parametrize(
    "left, right, rows",
    [
        ("1", "1.00", ["1,x"]),
        ("-0", "0", ["0,x"]),
        ("a", "A", []),
        ("1", "one", []),
        ("", "", []),
    ],
)
def test_values_are_compared_as_by_equals(left, right, rows):
    tables = f"table l\na, z\n{left}, \nend\ntable r\nb, c\n{right}, x\nend\n"
    result = answer("from l | join r on a = b | select a, c", tables)
    assert result == printed("a,c", *rows)


def test_tables_and_columns_are_named_in_any_letters():
    tables = TABLES + "table ages\nName, age\nBo, 25\nend\n"
    result = answer("from people | join AGES on NAME = name", tables)
    assert result == printed("name,city,age", "Bo,Oslo,25")


def test_a_table_joined_with_itself_has_duplicate_columns():
    assert_fails("duplicate column city", "from people | join PEOPLE on NAME = Name")


def test_a_table_of_the_join_column_alone_only_filters():
    tables = TABLES + "table seen\nwho\nBo\nBo\nend\n"
    result = answer("from people | join seen on name = who", tables)
    assert result == printed("name,city", "Bo,Oslo", "Bo,Oslo")


def test_words_of_the_stage_may_name_tables_and_columns():
    tables = "table on\non, join\n1, 2\nend\n"
    result = answer("from on | join on on on = on", tables)
    assert result == ("error line 5: duplicate column join\n\n", 1)
    result = answer("from on | select on | join on on on = on", tables)
    assert result == printed("on,join", "1,2")


@pytest.mark.parametrize(
    "stage, error",
    [
        ("join x on y = z", "unknown table x"),
        ("join towns on y = z", "unknown column y"),
        ("join towns on city = z", "unknown column z"),
        ("join towns on town = town", "unknown column town"),
        ("join towns on city = City", "unknown column City"),
        ("select name | join towns on city = town", "unknown column city"),
        ("select x | join y on a = b", "unknown column x"),
    ],
)
def test_unknown_names_in_the_order_written(stage, error):
    assert_fails(error, f"from people | {stage}")


@pytest.mark.parametrize(
    "wrong_join",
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
        "join towns on city = 1",
        'join towns on "Rome" = town',
        "join towns on city + 1 = town",
        "join from on city = town",
        "Join towns on city = town",
    ],
)
def test_bad_query(wrong_join):
    assert_fails("bad query", f"from nobody | {wrong_join}")
