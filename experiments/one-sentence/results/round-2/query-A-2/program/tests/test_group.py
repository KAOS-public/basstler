"""The stage `group`."""

import pytest

from test_main import run

PEOPLE = """table people
name,city,job,age
Ann,Rome,cook,31
Bo,Oslo,cook,25
Cy,Rome,cook,40
Di,Rome,,
Ed,Oslo,cook,26
Fay,Rome,,20
end
"""

ERROR_LINE = "error line 10: "


def check(stages, *lines):
    printed = "".join(f"{line}\n" for line in lines)
    assert run(PEOPLE + f"from people | {stages}\n") == (printed + "\n", 0)


def check_error(stages, message):
    out = run(PEOPLE + f"from people | {stages}\n")
    assert out == (f"{ERROR_LINE}{message}\n\n", 1)


def test_example():
    check(
        "group city, job: count() as n, average(age) as mean",
        "city,job,n,mean",
        "Rome,cook,2,35.5",
        "Oslo,cook,2,25.5",
        "Rome,,2,20",
    )


def test_all_calculations_in_the_order_written():
    check(
        "group city: max(age) as high, sum(age) as s, min(name) as first,"
        " max(name) as last, min(age) as low, count() as n",
        "city,high,s,first,last,low,n",
        "Rome,40,91,Ann,Fay,20,4",
        "Oslo,26,51,Bo,Ed,25,2",
    )


def test_headings_and_repeated_group_columns():
    check(
        "group CITY, City: count() as N",
        "city,N",
        "Rome,4",
        "Oslo,2",
    )


def test_only_missing_values_give_missing_results():
    check(
        'where name = "Di" | group city: count() as n, sum(age) as s,'
        " average(age) as a, min(job) as low, max(job) as high",
        "city,n,s,a,low,high",
        "Rome,1,,,,",
    )


def test_results_are_exact_and_usable_in_later_stages():
    check(
        "group job: average(age) as a, count() as n | let s = a * 3"
        " | sort n desc | select s, n",
        "s,n",
        "91.5,4",
        "60,2",
    )


def test_numbers_sort_before_texts_and_equal_numbers_group():
    text = "table t\nk,v\n9,b\n9.0,10\n09,9\nx,a\nX,a\nend\n"
    out = run(text + "from t | group k: min(v) as low, max(v) as high\n")
    assert out == ("k,low,high\n9,9,b\nx,a,a\nX,a,a\n\n", 0)


def test_no_rows():
    check("where age > 99 | group city: count() as n", "city,n")


def test_count_and_min_may_be_column_names():
    text = "table t\ncount,min\n1,2\nend\n"
    out = run(text + "from t | group count: sum(min) as sum\n")
    assert out == ("count,sum\n1,2\n\n", 0)


ERRORS = [
    ("group city: sum(name) as s", "not a number: Ann"),
    ("group city: average(job) as s", "not a number: cook"),
    ("group job: sum(city) as a, sum(name) as b", "not a number: Rome"),
    ("group nope: sum(name) as s", "unknown column nope"),
    ("group city: sum(name) as s, max(Nope) as m", "unknown column Nope"),
    ("group city: count() as City", "duplicate column City"),
    ("group city: count() as n, count() as N", "duplicate column N"),
    ("group city: count() as n | select age", "unknown column age"),
]

BAD_STAGES = [
    "group",
    "group city",
    "group city:",
    "group : count() as n",
    "group city, : count() as n",
    "group city count() as n",
    "group city: count() as n,",
    "group city: count()",
    "group city: count() n",
    "group city: count() as 1",
    "group city: count as n",
    "group city: count(age) as n",
    "group city: sum() as n",
    "group city: sum(1) as n",
    "group city: sum(age + 1) as n",
    "group city: sum(age, age) as n",
    "group city: median(age) as n",
    "group city: Count() as n",
    "group city: age as n",
    "group city: count() as n count() as m",
]


@pytest.mark.parametrize("stages, message", ERRORS)
def test_errors(stages, message):
    check_error(stages, message)


@pytest.mark.parametrize("stage", BAD_STAGES)
def test_bad_query(stage):
    check_error(stage, "bad query")
