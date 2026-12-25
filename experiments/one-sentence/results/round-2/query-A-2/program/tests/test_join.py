import pytest

from test_main import run

TABLES = """table people
name, city
Ann, Rome
Bo, Oslo
Cy, Paris
Di,
Ed, Rome
end
table towns
country, town, size
Italy, Rome, 3
Norway, Oslo, 1
Nowhere, , 0
Vatican, Rome, 2
end
"""
QUERY_LINE = TABLES.count("\n") + 1


def check(query, *printed):
    expected = "".join(f"{line}\n" for line in printed)
    assert run(TABLES + query + "\n") == (expected + "\n", 0)


def check_error(query, message):
    out = run(TABLES + query + "\n")
    assert out == (f"error line {QUERY_LINE}: {message}\n\n", 1)


def test_example():
    check(
        "from people | join towns on city = town",
        "name,city,country,size",
        "Ann,Rome,Italy,3",
        "Ann,Rome,Vatican,2",
        "Bo,Oslo,Norway,1",
        "Ed,Rome,Italy,3",
        "Ed,Rome,Vatican,2",
    )


def test_names_in_any_letters_keep_the_headings_of_the_tables():
    check(
        'from people | where name = "Bo" | join TOWNS on CITY = Town',
        "name,city,country,size",
        "Bo,Oslo,Norway,1",
    )


def test_later_stages_use_the_joined_columns():
    check(
        "from people | join towns on city = town | where size > 1 "
        "| group country: count() as n",
        "country,n",
        "Italy,2",
        "Vatican,2",
    )


def test_values_are_equal_as_in_where():
    tables = (
        "table a\nx\n7\n007\n7.0\nb\nB\n\nend\n"
        "table b\ny, z\n7.00, number\nb, text\n, missing\nend\n"
    )
    out = run(tables + "from a | join b on x = y\n")
    assert out == ("x,z\n7,number\n7,number\n7,number\nb,text\n\n", 0)


def test_calculated_values_find_partners():
    tables = "table a\nx\n2\nend\ntable b\ny, z\n4, four\nend\n"
    out = run(tables + "from a | let d = x * 2 | join b on d = y\n")
    assert out == ("x,d,z\n2,4,four\n\n", 0)


def test_no_partners_leaves_the_headings():
    check("from people | join towns on name = town", "name,city,country,size")


@pytest.mark.parametrize(
    "query, message",
    [
        ("from people | join nobody on x = y", "unknown table nobody"),
        ("from people | join towns on x = y", "unknown column x"),
        ("from people | join towns on city = y", "unknown column y"),
        ("from people | join towns on town = city", "unknown column town"),
        ("from people | join towns on city = City", "unknown column City"),
        ("from nobody | join none on x = y", "unknown table nobody"),
        ("from people | join people on city = city", "duplicate column name"),
        ("from people | join people on name = city", "duplicate column name"),
    ],
)
def test_errors(query, message):
    check_error(query, message)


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
        "join towns on city town",
        "join towns on city != town",
        "join towns on city == town",
        'join towns on city = "Rome"',
        "join towns on city = town town",
        "join select on city = town",
    ],
)
def test_bad_join(stage):
    check_error(f"from people | {stage}", "bad query")
