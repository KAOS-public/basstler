import pytest

from test_let import failed, printed
from test_main import run

PEOPLE = (
    "table people\nName, City, job, age\n"
    "Ann, Rome, cook, 31\n"
    "Bo, Oslo, cook, 25\n"
    "Cy, Rome, cook, 40\n"
    "Di, Rome, baker, 19\n"
    "end\n"
)


def answer(stages, table=PEOPLE):
    return run(f"{table}from {table.split()[1]} | {stages}\n")


def one_column(*cells):
    """Returns a table t with the columns g, x and one group."""
    return "table t\ng, x\n" + "".join(f"1, {cell}\n" for cell in cells) + "end\n"


ALL = "count() as n, sum(x) as s, average(x) as a, min(x) as lo, max(x) as hi"


def test_example():
    stages = "group city, job: count() as n, average(age) as mean"
    assert answer(stages) == printed(
        "City,job,n,mean", "Rome,cook,2,35.5", "Oslo,cook,1,25", "Rome,baker,1,19"
    )


def test_all_calculations():
    table = one_column("3", "-1", "2.5")
    assert answer(f"group g: {ALL}", table) == printed(
        "g,n,s,a,lo,hi", "1,3,4.5,1.5,-1,3"
    )


def test_a_column_named_again_is_ignored():
    stages = "group CITY, job, city: count() as n"
    assert answer(stages) == printed(
        "City,job,n", "Rome,cook,2", "Oslo,cook,1", "Rome,baker,1"
    )


def test_min_and_max_of_texts_and_numbers():
    stages = "group job: min(name) as a, max(NAME) as b"
    assert answer(stages) == printed("job,a,b", "cook,Ann,Cy", "baker,Di,Di")
    mixed = one_column("b", "10", "B", "9")
    stages = "group g: min(x) as lo, max(x) as hi"
    assert answer(stages, mixed) == printed("g,lo,hi", "1,9,b")


def test_missing_values_in_calculations():
    table = one_column("3", "", "1")
    assert answer(f"group g: {ALL}", table) == printed("g,n,s,a,lo,hi", "1,3,,,1,3")


def test_only_missing_values():
    table = one_column("", "")
    assert answer(f"group g: {ALL}", table) == printed("g,n,s,a,lo,hi", "1,2,,,,")


def test_missing_is_a_value_of_its_own_and_numbers_count_by_value():
    table = "table t\na, b\n, 1\n1.0, 1\n, 1\n1, 1\n, \n0, 1\nend\n"
    assert answer("group a, b: count() as n", table) == printed(
        "a,b,n", ",1,2", "1,1,2", ",,1", "0,1,1"
    )


def test_values_are_exact():
    table = one_column("1", "0", "0")
    stages = "group g: average(x) as a | where a * 3 = 1"
    assert answer(stages, table) == printed("g,a", "1,0.33")


def test_no_rows():
    table = "table t\ng, x\nend\n"
    assert answer(f"group g: {ALL}", table) == printed("g,n,s,a,lo,hi")


def test_later_stages_see_only_the_new_columns():
    stages = "group city: count() as n | sort n | select n, city"
    assert answer(stages) == printed("n,City", "1,Oslo", "3,Rome")
    stages = "group city: count() as n | select age"
    assert answer(stages) == failed("unknown column age", PEOPLE)


def test_words_of_the_stage_are_still_names():
    table = "table t\ngroup, count, sum\n1, 2, 3\nend\n"
    stages = "group group, count: sum(sum) as average"
    assert answer(stages, table) == printed("group,count,average", "1,2,3")


@pytest.mark.parametrize("function", ["sum", "average"])
@pytest.mark.parametrize("cells", [["x"], ["", "x"], ["1", "x", "y"]])
def test_text_is_not_a_number(function, cells):
    table = one_column(*cells)
    stages = f"group g: {function}(x) as s"
    assert answer(stages, table) == failed("not a number: x", table)


def test_the_first_row_with_a_text_is_reported():
    table = "table t\ng, x, y\n1, 1, 1\n2, 1, p\n1, q, 1\nend\n"
    stages = "group g: sum(x) as a, sum(y) as b"
    assert answer(stages, table) == failed("not a number: p", table)


@pytest.mark.parametrize(
    "wrong_stage, message",
    [
        ("group x, y: count() as n", "unknown column x"),
        ("group city, y: sum(z) as n", "unknown column y"),
        ("group city: sum(name) as a, min(z) as b, max(y) as c", "unknown column z"),
        ("group city: count() as CITY", "duplicate column CITY"),
        ("group city: count() as n, max(age) as N", "duplicate column N"),
    ],
)
def test_wrong_names(wrong_stage, message):
    assert answer(wrong_stage) == failed(message, PEOPLE)


@pytest.mark.parametrize(
    "malformed",
    [
        "group",
        "group city",
        "group city:",
        "group : count() as n",
        "group city count() as n",
        "group city, : count() as n",
        "group city: count() as n,",
        "group city: count()",
        "group city: count() n",
        "group city: count() as",
        "group city: count() as 1",
        "group city: count as n",
        "group city: count(age) as n",
        "group city: sum() as n",
        "group city: sum(1) as n",
        'group city: sum("a") as n',
        "group city: sum(age + 1) as n",
        "group city: sum(age, age) as n",
        "group city: sum(age as n",
        "group city: median(age) as n",
        "group city: COUNT() as n",
        "group city: count() as n max(age) as m",
        "group city:: count() as n",
        "Group city: count() as n",
    ],
)
def test_bad_query(malformed):
    assert answer(malformed) == failed("bad query", PEOPLE)
