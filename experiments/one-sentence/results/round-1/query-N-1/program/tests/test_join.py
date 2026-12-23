import pytest
from test_main import run

TABLES = """table people
name, city
Ann, Oslo
Bo, Rome
Cy,
Di, oslo
Ed, Oslo
end
table Towns
id, Town, size
1, Oslo, 7
2, , 8
3, Paris, 9
4, Oslo, 5
end
"""

# The number of the first line behind the tables.
LINE = TABLES.count("\n") + 1


def ask(query):
    return run(TABLES + query + "\n")


def test_rows_are_combined_in_order_and_those_without_partner_disappear():
    out = (
        "name,city,id,size\n"
        "Ann,Oslo,1,7\nAnn,Oslo,4,5\nEd,Oslo,1,7\nEd,Oslo,4,5\n\n"
    )
    assert ask("from people | join towns on city = town") == (out, 0)


def test_names_ignore_case_and_headings_stay_as_in_their_tables():
    query = "from PEOPLE | join TOWNS on CITY = TOWN | select NAME, SIZE, ID"
    out = "name,size,id\nAnn,7,1\nAnn,5,4\nEd,7,1\nEd,5,4\n\n"
    assert ask(query) == (out, 0)


@pytest.mark.parametrize(
    "left, right, matches",
    [
        ("3.50", "3.5", True),
        ("007", "7", True),
        ("a", "a", True),
        ("a", "A", False),
        ("", "", False),
        ("1.001", "1.002", False),
    ],
)
def test_partners_are_those_for_which_equals_is_true(left, right, matches):
    text = f"table l\na, x\n{left}, 1\nend\ntable r\nb, y\n{right}, 2\nend\n"
    rows = f"{run(text + 'from l | select a')[0].split()[-1]},1,2\n" if matches else ""
    assert run(text + "from l | join r on a = b\n") == (f"a,x,y\n{rows}\n", 0)


@pytest.mark.parametrize(
    "value, partner, matches",
    [('"7"', "7", False), ('"a"', "a", True), ("1 / 3", "0.33", False)],
)
def test_worked_out_values_keep_their_kind_and_exactness(value, partner, matches):
    text = f"table t\nx\n1\nend\ntable r\nb, y\n{partner}, 2\nend\n"
    out, code = run(text + f"from t | let a = {value} | join r on a = b | select y\n")
    assert (out, code) == ("y\n2\n\n" if matches else "y\n\n", 0)


@pytest.mark.parametrize(
    "right, header, row",
    [("a", "x,b,c", "1,2,3"), ("b", "x,a,c", "2,1,3"), ("c", "x,a,b", "3,1,2")],
)
def test_the_right_column_may_stand_anywhere_and_only_it_is_left_out(
    right, header, row
):
    value = {"a": 1, "b": 2, "c": 3}[right]
    text = f"table t\nx\n{value}\nend\ntable r\na, b, c\n1, 2, 3\nend\n"
    out = f"{header}\n{row}\n\n"
    assert run(text + f"from t | join r on x = {right}\n") == (out, 0)


def test_a_column_name_that_both_tables_keep_is_a_duplicate():
    stages = "join towns on city = town | join towns on size = size"
    out = f"error line {LINE}: duplicate column id\n\n"
    assert ask(f"from people | {stages}") == (out, 1)


def test_a_table_can_be_joined_with_itself_and_stays_as_it_was():
    text = "table t\na\n1\n2\n1\nend\nfrom t | join t on a = a\nfrom t\n"
    assert run(text) == ("a\n1\n1\n2\n1\n1\n\na\n1\n2\n1\n\n", 0)


def test_join_without_rows_still_has_all_columns():
    query = 'from people | where name = "x" | join towns on city = town'
    assert ask(query) == ("name,city,id,size\n\n", 0)


@pytest.mark.parametrize(
    "stages, message",
    [
        ("join pets on x = y", "unknown table pets"),
        ("join towns on x = y", "unknown column x"),
        ("join towns on town = town", "unknown column town"),
        ("join towns on city = City", "unknown column City"),
        ('where name = "x" | join towns on city = y', "unknown column y"),
        ("rename name as SIZE | join towns on city = town", "duplicate column size"),
        ("rename name as ID | join towns on city = y", "unknown column y"),
        ("where x = 1 | join pets on city = town", "unknown column x"),
        ("join pets on city = town | where", "bad query"),
    ],
)
def test_join_errors(stages, message):
    out = f"error line {LINE}: {message}\n\n"
    assert ask(f"from people | {stages}") == (out, 1)


def test_the_joined_table_must_be_defined_above():
    text = "table t\na\nend\nfrom t | join u on a = a\ntable u\na\nend\n"
    assert run(text) == ("error line 4: unknown table u\n\n", 1)


@pytest.mark.parametrize(
    "stage",
    [
        "join",
        "join towns",
        "join towns on",
        "join towns on city",
        "join towns on city =",
        "join towns city = town",
        "join towns on city town",
        "join towns on city != town",
        "join towns on city == town",
        'join towns on city = "Oslo"',
        "join towns on 1 = town",
        "join towns on city = town, name = id",
        "join towns On city = town",
        "Join towns on city = town",
        "select join",
        "select on",
    ],
)
def test_bad_join(stage):
    out = f"error line {LINE}: bad query\n\n"
    assert ask(f"from people | {stage}") == (out, 1)
