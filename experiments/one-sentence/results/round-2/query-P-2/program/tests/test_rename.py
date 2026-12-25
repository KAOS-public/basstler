import pytest

from test_main import PEOPLE, run

CITIES = "table people\nname, age, city\nAnn, 31, Rome\nBo, , Oslo\nend\n"


def answer(stages, table=CITIES):
    return run(f"{table}from people | {stages}\n")


def printed(*lines):
    return "".join(f"{line}\n" for line in lines) + "\n", 0


def failed(message, table=CITIES):
    number = table.count("\n") + 1
    return f"error line {number}: {message}\n\n", 1


def test_example_swaps_two_names():
    result = answer("rename name as city, city as name")
    assert result == printed("city,age,name", "Ann,31,Rome", "Bo,,Oslo")


@pytest.mark.parametrize(
    "stages, header",
    [
        ("rename age as Years", "name,Years,city"),
        ("rename AGE as years", "name,years,city"),
        ("rename name as NAME", "NAME,age,city"),
        ("rename age as age", "name,age,city"),
        ("rename name as age, age as city, city as name", "age,city,name"),
        ("rename city as c, name as n", "n,age,c"),
        ("rename name as as", "as,age,city"),
        ("rename name as rename | rename rename as sort", "sort,age,city"),
    ],
)
def test_new_names(stages, header):
    assert answer(stages) == printed(header, "Ann,31,Rome", "Bo,,Oslo")


def test_later_stages_use_the_new_names():
    stages = "rename age as city, city as age | where city > 1 | select age"
    assert answer(stages) == printed("age", "Rome")


@pytest.mark.parametrize(
    "stage",
    [
        "rename",
        "rename name",
        "rename name as",
        "rename name city",
        "rename name AS city",
        "rename name as city,",
        "rename name as 1",
        'rename name as "x"',
        'rename "name" as x',
        "rename name as from",
        "rename select as x",
        "rename name as x y",
        "Rename name as x",
        "rename name as x, name as y",
        "rename name as x, age as y, NAME as x",
        "rename z as x, Z as y",
    ],
)
def test_bad_query(stage):
    assert answer(stage) == failed("bad query")


def test_naming_an_old_column_twice_goes_before_an_unknown_table():
    result = run("from nobody | rename a as b, a as c\n")
    assert result == ("error line 1: bad query\n\n", 1)


@pytest.mark.parametrize(
    "stage, name",
    [
        ("rename x as y", "x"),
        ("rename name as age, x as a, y as b", "x"),
        ("rename Zed as name", "Zed"),
    ],
)
def test_unknown_old_names_go_before_duplicates(stage, name):
    assert answer(stage) == failed(f"unknown column {name}")


@pytest.mark.parametrize(
    "stage, name",
    [
        ("rename name as age", "age"),
        ("rename age as name", "name"),
        ("rename age as NAME", "NAME"),
        ("rename name as AGE", "age"),
        ("rename city as x, name as x", "x"),
        ("rename name as x, age as y, city as X", "X"),
        ("rename age as city, city as city", "city"),
        ("rename name as city, age as city", "city"),
        ("rename name as age | select x", "age"),
    ],
)
def test_duplicate_column(stage, name):
    assert answer(stage) == failed(f"duplicate column {name}")


def test_duplicates_are_found_without_rows():
    table = "table people\na, b\nend\n"
    result = answer("rename a as b", table)
    assert result == failed("duplicate column b", table)


@pytest.mark.parametrize(
    "stage", ["where a = 1", "where a = 9", "sort a", "rename c as d"]
)
def test_every_stage_rejects_duplicates_of_the_table(stage):
    table = "table people\na, b, c, B\n1, 2, 3, 4\nend\n"
    result = answer(stage, table)
    assert result == failed("duplicate column B", table)


def test_unknown_names_go_before_duplicates_of_the_table():
    table = "table people\na, a\nend\n"
    result = answer("where a = x", table)
    assert result == failed("unknown column x", table)


def test_from_alone_is_no_stage_and_select_may_drop_duplicates():
    table = "table people\na, b, A\n1, 2, 3\nend\n"
    assert run(table + "from people\n") == printed("a,b,A", "1,2,3")
    assert answer("select A, b", table) == printed("a,b", "1,2")


def test_the_duplicate_is_shown_as_a_header_shows_it():
    table = "table people\n1.50, b, 1.50\nend\n"
    result = answer("select b | rename b as c", table)
    assert result == printed("c")
    result = answer("rename b as c", table)
    assert result == failed("duplicate column 1.5", table)


def test_queries_below_a_duplicate_still_run():
    queries = "from people | rename name as age\nfrom people | select name\n"
    out = "error line 6: duplicate column age\n\nname\nAnn\nBo\n\n"
    assert run(PEOPLE + queries) == (out, 1)
