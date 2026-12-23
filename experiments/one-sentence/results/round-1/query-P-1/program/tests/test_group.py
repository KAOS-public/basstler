import pytest
from test_main import run

PEOPLE = (
    "table people\nName, City, job, age\n"
    "Ann, Rome, cook, 31\nBo, Oslo, cook, 25\nCy, Rome, cook, 40\n"
    "Di, Rome, smith, 19\nend\n"
)


def grouped(stages, table=PEOPLE, name="people"):
    out, code = run(f"{table}from {name} | {stages}\n")
    assert code == 0, out
    return out.split("\n")[:-2]


def small(rows, stages):
    """Returns the lines of the result for a table with columns g and v."""
    table = "table t\ng, v\n" + "".join(f"{row}\n" for row in rows) + "end\n"
    return grouped(stages, table, "t")


def test_group_example():
    stages = "group city, job: count() as n, average(age) as mean"
    assert grouped(stages) == [
        "City,job,n,mean",
        "Rome,cook,2,35.5",
        "Oslo,cook,1,25",
        "Rome,smith,1,19",
    ]


def test_every_calculation():
    stages = (
        "group job: sum(age) as s, min(name) as first, max(Name) as Last,"
        " min(age) as young, max(age) as old"
    )
    assert grouped(stages) == [
        "job,s,first,Last,young,old",
        "cook,96,Ann,Cy,25,40",
        "smith,19,Di,Di,19,19",
    ]


def test_columns_named_again_are_ignored():
    stages = "group job, CITY, Job, city: count() as n"
    assert grouped(stages)[0] == "job,City,n"


def test_group_column_can_be_calculated_on():
    assert grouped("group city: max(city) as top") == [
        "City,top",
        "Rome,Rome",
        "Oslo,Oslo",
    ]


def test_later_stages_use_the_result():
    stages = "group city: count() as n | sort n | where n > 0 | select n, city"
    assert grouped(stages) == ["n,City", "1,Oslo", "3,Rome"]


def test_equal_numbers_are_one_combination_and_exact_ones_differ():
    rows = ["1, 1", "01.0, 2", "1.001, 3", "1.002, 4"]
    assert small(rows, "group g: sum(v) as s") == ["g,s", "1,3", "1,3", "1,4"]


def test_missing_is_a_combination_of_its_own():
    rows = [", 1", "a, 2", ", 3"]
    assert small(rows, "group g: count() as n") == ["g,n", ",2", "a,1"]


def test_calculations_leave_missing_values_out():
    rows = ["a, 2", "a, ", "a, 4", "b, "]
    stages = (
        "group g: count() as n, sum(v) as s, average(v) as m,"
        " min(v) as low, max(v) as high"
    )
    assert small(rows, stages) == [
        "g,n,s,m,low,high",
        "a,3,6,3,2,4",
        "b,1,,,,",
    ]


def test_numbers_come_before_texts():
    rows = ["a, x", "a, 10", "a, 9", "a, B"]
    stages = "group g: min(v) as low, max(v) as high"
    assert small(rows, stages) == ["g,low,high", "a,9,x"]


def test_average_is_exact():
    rows = ["a, 1", "a, 0", "a, 0"]
    stages = "group g: average(v) as m | let x = m * 3"
    assert small(rows, stages) == ["g,m,x", "a,0.33,1"]


def test_table_without_rows():
    stages = "group g: count() as n, sum(v) as s"
    assert small([], stages) == ["g,n,s"]


@pytest.mark.parametrize("word", ["group", "count", "sum", "as"])
def test_words_of_grouping_can_name_columns(word):
    table = f"table t\n{word}\n2\n2\nend\n"
    stages = f"group {word}: sum({word}) as total"
    assert grouped(stages, table, "t") == [f"{word},total", "2,4"]


@pytest.mark.parametrize(
    "stage",
    [
        "group",
        "group city",
        "group city:",
        "group : count() as n",
        "group city, : count() as n",
        "group city job: count() as n",
        "group city: count() as n,",
        "group city: count() as n max(age) as m",
        "group city: count()",
        "group city: count() n",
        "group city: count() as",
        "group city: count() as from",
        "group city: count as n",
        "group city: count(age) as n",
        "group city: sum() as n",
        "group city: sum(age as n",
        "group city: sum(age, job) as n",
        "group city: sum(age + 1) as n",
        "group city: sum(1) as n",
        "group city: Count() as n",
        "group city: mean(age) as n",
        "Group city: count() as n",
        "group zz: count() as n |",
    ],
)
def test_bad_group(stage):
    out = run(f"{PEOPLE}from people | {stage}\n")
    assert out == ("error line 8: bad query\n\n", 1)


@pytest.mark.parametrize(
    "stage, complaint",
    [
        ("group x, y: sum(z) as s", "unknown column x"),
        ("group city: sum(y) as s, max(z) as t", "unknown column y"),
        ("group city: sum(name) as s, max(z) as t", "unknown column z"),
        ("group city: sum(name) as s", "not a number: Ann"),
        ("group city: average(job) as s", "not a number: cook"),
        ("group city: sum(job) as s, sum(name) as t", "not a number: cook"),
        ("group city: count() as CITY", "duplicate column CITY"),
        ("group job: count() as n, max(age) as N", "duplicate column N"),
        ("group city: count() as n | select age", "unknown column age"),
    ],
)
def test_group_errors(stage, complaint):
    out = run(f"{PEOPLE}from people | {stage}\n")
    assert out == (f"error line 8: {complaint}\n\n", 1)


def test_first_text_from_the_top_is_reported():
    table = "table t\ng, v, w\na, 1, 2\nb, 2, late\na, later, 3\nend\n"
    out = run(f"{table}from t | group g: sum(v) as s, sum(w) as t\n")
    assert out == ("error line 7: not a number: late\n\n", 1)
