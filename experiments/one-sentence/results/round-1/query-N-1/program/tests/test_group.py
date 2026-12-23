"""The stage `group`."""

import pytest

from test_main import run

PEOPLE = """table people
Name, City, job, age
Ann, Oslo, cook, 31
Bo, Rome, cook, 25
Cy, Oslo, cook, 40
Di, , cook,
Ed, , cook, 20
Fay, Oslo, smith,
end
"""


def ask(query):
    return run(PEOPLE + query + "\n")


def error(message):
    return f"error line 10: {message}\n\n", 1


def test_example():
    query = "from people | group city, job: count() as n, average(age) as Mean"
    out = "City,job,n,Mean\nOslo,cook,2,35.5\nRome,cook,1,25\n,cook,2,20\n"
    assert ask(query) == (out + "Oslo,smith,1,\n\n", 0)


def test_all_functions_leave_missing_values_out():
    query = (
        "from people | group job: count() as n, sum(age) as s, "
        "average(age) as a, min(age) as low, max(age) as high"
    )
    out = "job,n,s,a,low,high\ncook,5,116,29,20,40\nsmith,1,,,,\n\n"
    assert ask(query) == (out, 0)


def test_repeated_group_column_is_ignored():
    query = "from people | group job, JOB: count() as n"
    assert ask(query) == ("job,n\ncook,5\nsmith,1\n\n", 0)


def test_min_and_max_of_texts_and_numbers():
    text = "table t\ng, v\n1, b\n1, Z\n1, 100\n1,\n1, 9\nend\n"
    query = "from t | group g: min(v) as low, max(v) as high"
    assert run(text + query + "\n") == ("g,low,high\n1,9,b\n\n", 0)


def test_values_are_told_apart_exactly():
    text = "table t\nv\n3.5\n3.50\n1.001\n1.002\nend\n"
    query = "from t | group v: count() as n"
    assert run(text + query + "\n") == ("v,n\n3.5,2\n1,1\n1,1\n\n", 0)


def test_a_quoted_text_is_not_the_number():
    query = 'from people | let x = "7" | group x: count() as n | where x = "7"'
    assert ask(query) == ("x,n\n7,6\n\n", 0)


def test_results_stay_exact():
    query = (
        "from people | let t = age / 3 | group job: sum(t) as s "
        "| where s * 3 = 116 | select job"
    )
    assert ask(query) == ("job\ncook\n\n", 0)


def test_no_rows_give_no_groups():
    query = "from people | where 1 = 2 | group job: sum(name) as s"
    assert ask(query) == ("job,s\n\n", 0)


@pytest.mark.parametrize(
    "stage",
    [
        "group",
        "group job",
        "group job:",
        "group : count() as n",
        "group job count() as n",
        "group job: count()",
        "group job: count() n",
        "group job: count() as",
        "group job: count as n",
        "group job: count(age) as n",
        "group job: sum() as n",
        "group job: sum(age, age) as n",
        "group job: sum(age + 1) as n",
        "group job: sum(1) as n",
        "group job: median(age) as n",
        "group job: Count() as n",
        "group job: count() as n,",
        "group job: count() as sum",
        "group job: count() + 1 as n",
        "let count = 1",
        "let group = 1",
        "rename age as average",
        "select min",
        "select max",
    ],
)
def test_bad_query(stage):
    assert ask(f"from people | {stage}") == error("bad query")


@pytest.mark.parametrize(
    "stage, message",
    [
        ("group x: sum(y) as n", "unknown column x"),
        ("group job: sum(Y) as n, min(z) as m", "unknown column Y"),
        ("group job: sum(name) as job, max(z) as m", "unknown column z"),
        ("group job: sum(name) as JOB", "duplicate column JOB"),
        ("group job: count() as n, count() as N", "duplicate column N"),
        ("group job: sum(name) as s", "not a number: Ann"),
        ("group job: average(city) as s", "not a number: Oslo"),
        # Row by row, then from left to right, whatever the groups are.
        ("group name: sum(city) as c, sum(job) as j", "not a number: Oslo"),
        ("group name: sum(job) as j, sum(city) as c", "not a number: cook"),
    ],
)
def test_errors(stage, message):
    assert ask(f"from people | {stage}") == error(message)


def test_earlier_row_goes_before_earlier_aggregation():
    text = "table t\na, b\n1, x\ny, 1\nend\nfrom t | group a: sum(a) as s, sum(b) as u\n"
    assert run(text) == ("error line 6: not a number: x\n\n", 1)
