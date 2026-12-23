import pytest
from test_main import PEOPLE, run

CITIES = "table people\nName, city, age\nAnn, Rome, 31\nBo, Oslo, 25\nend\n"
ROWS = "Ann,Rome,31\nBo,Oslo,25\n\n"


@pytest.mark.parametrize(
    "stages, header",
    [
        ("rename name as who", "who,city,age"),
        ("rename NAME as Who, Age as years", "Who,city,years"),
        ("rename name as city, city as name", "city,name,age"),
        ("rename name as city, city as age, age as name", "city,age,name"),
        ("rename name as NAME", "NAME,city,age"),
        ("rename name as x | rename x as y", "y,city,age"),
        ("rename name as as", "as,city,age"),
        ("rename name as rename", "rename,city,age"),
    ],
)
def test_columns_get_new_names_and_keep_their_places(stages, header):
    out = run(f"{CITIES}from people | {stages}\n")
    assert out == (f"{header}\n{ROWS}", 0)


def test_later_stages_use_the_new_names():
    query = "from people | rename age as n | sort n | where n > 1 | select N\n"
    assert run(CITIES + query) == ("n\n25\n31\n\n", 0)


@pytest.mark.parametrize(
    "stages",
    [
        "rename",
        "rename name",
        "rename name as",
        "rename name who",
        "rename name AS who",
        "rename name as who,",
        "rename name as who city as town",
        "rename name as from",
        "rename select as who",
        "rename name as 1",
        'rename name as "who"',
        "rename name as x, name as y",
        "rename name as x, NAME as x",
        "rename zz as x, ZZ as y",
        "select zz | rename name as x, name as y",
    ],
)
def test_bad_renaming(stages):
    out = run(f"{PEOPLE}from people | {stages}\n")
    assert out == ("error line 6: bad query\n\n", 1)


@pytest.mark.parametrize(
    "stages, complaint",
    [
        ("rename Zz as x", "unknown column Zz"),
        ("rename name as age, x as y, z as w", "unknown column x"),
        ("rename name as x | rename name as y", "unknown column name"),
        ("rename name as AGE", "duplicate column age"),
        ("rename age as NAME", "duplicate column NAME"),
        ("rename name as x, age as X", "duplicate column X"),
        ("rename name as age | select zz", "duplicate column age"),
    ],
)
def test_rename_errors(stages, complaint):
    out = run(f"{PEOPLE}from people | {stages}\n")
    assert out == (f"error line 6: {complaint}\n\n", 1)


def test_first_repeating_column_from_the_left_is_reported():
    query = "from people | rename name as b, city as c, age as B\n"
    assert run(CITIES + query) == ("error line 6: duplicate column B\n\n", 1)


TWICE = "table t\n1.005, b, B, 1.005\n1, 2, 3, 4\nend\n"


@pytest.mark.parametrize(
    "stages, complaint",
    [
        ("where b = 2", "duplicate column B"),
        ("sort b", "duplicate column B"),
        ("rename b as c", "duplicate column 1.01"),
        ("where zz = 1", "unknown column zz"),
        ("sort zz", "unknown column zz"),
        ("select zz", "unknown column zz"),
        ("rename zz as c", "unknown column zz"),
    ],
)
def test_no_stage_passes_duplicate_names_on(stages, complaint):
    out = run(f"{TWICE}from t | {stages}\n")
    assert out == (f"error line 5: {complaint}\n\n", 1)


def test_stage_without_duplicates_in_its_result_is_fine():
    assert run(f"{TWICE}from t | select b\n") == ("b\n2\n\n", 0)


def test_table_without_stages_is_printed_as_it_is():
    assert run(f"{TWICE}from t\n") == ("1.01,b,B,1.01\n1,2,3,4\n\n", 0)


def test_names_that_only_look_alike_when_shown_differ():
    text = "table t\n1.001, 1.002\nend\nfrom t | where 1 = 1\n"
    assert run(text) == ("1,1\n\n", 0)
