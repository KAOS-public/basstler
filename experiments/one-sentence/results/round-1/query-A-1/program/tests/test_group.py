"""The `group` stage."""
import pytest

from test_main import run

PEOPLE = (
    "table people\n"
    "name, city, job, age\n"
    "Ann, Rome, cook, 31\n"
    "Bo, Oslo, cook, 25\n"
    "Cy, Rome, cook, 40\n"
    "Di, Rome, pilot, \n"
    "Ed, , cook, 50\n"
    "Fy, , cook, 51\n"
    "end\n"
)
EMPTY = "table none\nname, age\nend\n"


def assert_table(table, query, *lines):
    assert run(table + query + "\n") == (0, "\n".join(lines) + "\n\n")


def assert_error(table, query, message):
    line = len(table.splitlines()) + 1
    assert run(table + query + "\n") == (1, f"error line {line}: {message}\n\n")


def test_groups_in_order_of_first_appearance_with_missing_as_a_value():
    assert_table(
        PEOPLE,
        "from people | group city, job: count() as n, average(age) as mean",
        "city,job,n,mean",
        "Rome,cook,2,35.5",
        "Oslo,cook,1,25",
        "Rome,pilot,1,",
        ",cook,2,50.5",
    )


def test_all_calculations_pass_over_missing_values():
    query = (
        "from people | group city: count() as n, sum(age) as s, "
        "average(age) as a, min(age) as lo, max(age) as hi"
    )
    assert_table(
        PEOPLE,
        query,
        "city,n,s,a,lo,hi",
        "Rome,3,71,35.5,31,40",
        "Oslo,1,25,25,25,25",
        ",2,101,50.5,50,51",
    )


def test_only_missing_values_give_missing():
    query = (
        "from people | where job = \"pilot\" | group job: sum(age) as s, "
        "average(age) as a, min(age) as lo, max(age) as hi"
    )
    assert_table(PEOPLE, query, "job,s,a,lo,hi", "pilot,,,,")


def test_min_and_max_follow_the_order_of_less_than():
    table = "table t\ng, v\n1, b\n1, 10\n1, B\n1, 9\n1, a\nend\n"
    query = "from t | group g: min(v) as lo, max(v) as hi"
    assert_table(table, query, "g,lo,hi", "1,9,b")


def test_equal_numbers_are_one_combination_and_letters_of_texts_count():
    table = "table t\nv\n1\n1.0\na\nA\nend\n"
    query = "from t | group v: count() as n"
    assert_table(table, query, "v,n", "1,2", "a,1", "A,1")


def test_sums_are_exact():
    table = "table t\ng, v\n1, 0.004\n1, 0.004\nend\n"
    assert_table(table, "from t | group g: sum(v) as s", "g,s", "1,0.01")


def test_a_column_named_again_is_ignored_and_headings_are_kept():
    query = "from people | group JOB, job, Job: count() as N"
    assert_table(PEOPLE, query, "job,N", "cook,5", "pilot,1")


def test_later_stages_see_the_new_table():
    query = "from people | group city: count() as n | sort n desc | where n > 1"
    assert_table(PEOPLE, query, "city,n", "Rome,3", ",2")


def test_no_rows_give_no_groups():
    query = "from none | group name: sum(age) as s"
    assert_table(EMPTY, query, "name,s")


def test_words_of_the_stage_are_still_names():
    table = "table group\ncount, as, sum\n1, 2, 3\nend\n"
    query = "from group | group count, as: sum(sum) as min, count() as max"
    assert_table(table, query, "count,as,min,max", "1,2,3,1")


@pytest.mark.parametrize("function", ["sum", "average"])
def test_text_is_not_a_number(function):
    query = f"from people | group city: {function}(name) as x"
    assert_error(PEOPLE, query, "not a number: Ann")


@pytest.mark.parametrize("table", [PEOPLE, EMPTY])
@pytest.mark.parametrize(
    "stage, name",
    [
        ("group x, y: count() as n", "x"),
        ("group name, x: sum(y) as n", "x"),
        ("group name: sum(age) as n, min(y) as m, max(z) as k", "y"),
    ],
)
def test_first_unknown_column(table, stage, name):
    source = table.split()[1]
    assert_error(table, f"from {source} | {stage}", f"unknown column {name}")


@pytest.mark.parametrize(
    "stage, name",
    [
        ("group city: count() as City", "City"),
        ("group city: count() as n, count() as N", "N"),
    ],
)
def test_duplicate_column(stage, name):
    assert_error(PEOPLE, f"from people | {stage}", f"duplicate column {name}")


@pytest.mark.parametrize(
    "stage",
    [
        "group",
        "group city",
        "group city:",
        "group : count() as n",
        "group city, : count() as n",
        "group city count() as n",
        "group city: count()",
        "group city: count() n",
        "group city: count() as",
        "group city: count() as 1",
        "group city: count as n",
        "group city: count(age) as n",
        "group city: sum() as n",
        "group city: sum(1) as n",
        "group city: sum(age + 1) as n",
        "group city: sum(age as n",
        "group city: median(age) as n",
        "group city: COUNT() as n",
        "group city: count() as n,",
        "group city: count() as n m",
        "group city: count() as n: count() as m",
    ],
)
def test_bad_group(stage):
    assert_error(PEOPLE, f"from people | {stage}", "bad query")
