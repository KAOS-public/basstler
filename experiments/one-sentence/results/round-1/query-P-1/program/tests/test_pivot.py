import pytest
from test_main import run

SALES = (
    "table sales\nshop, quarter, amount\n"
    "north, Q2, 5\nsouth, Q1, 7\nnorth, Q1, 1\nnorth, Q1, 2\nend\n"
)


def pivoted(table, stages):
    """Returns the lines of the result of the stages on the table t."""
    out, code = run(f"table t\n{table}end\nfrom t | {stages}\n")
    assert code == 0, out
    return out.split("\n")[:-2]


def test_example():
    out = run(f"{SALES}from sales | pivot quarter: sum(amount)\n")
    assert out == ("shop,Q1,Q2\nnorth,3,5\nsouth,7,\n\n", 0)


@pytest.mark.parametrize(
    "calculation, north, south",
    [
        ("sum(amount)", "3,5", "7,"),
        ("average(AMOUNT)", "1.5,5", "7,"),
        ("min(amount)", "1,5", "7,"),
        ("max(amount)", "2,5", "7,"),
    ],
)
def test_every_calculation_of_a_column(calculation, north, south):
    out = run(f"{SALES}from sales | pivot Quarter: {calculation}\n")
    assert out == (f"shop,Q1,Q2\nnorth,{north}\nsouth,{south}\n\n", 0)


def test_count_keeps_all_other_columns():
    table = "a, k, b\n1, x, 2\n1, x, 2\n1, y, 3\n"
    assert pivoted(table, "pivot k: count()") == [
        "a,b,x,y",
        "1,2,2,",
        "1,3,,1",
    ]


def test_rows_without_a_value_are_dropped():
    table = "g, k, v\na, , text\nb, x, 1\n"
    assert pivoted(table, "pivot k: sum(v)") == ["g,x", "b,1"]


def test_missing_is_a_value_in_staying_columns_and_in_cells():
    table = "g, k, v\n, x, \n, y, 2\na, x, 1\n"
    assert pivoted(table, "pivot k: sum(v)") == ["g,x,y", ",,2", "a,1,"]
    lines = pivoted("g, k, v\na, x, \n", "pivot k: count()")
    assert lines == ["g,v,x", "a,,1"]


def test_without_staying_columns_there_is_one_row():
    table = "k, v\nx, 1\ny, 2\nx, 3\n"
    assert pivoted(table, "pivot k: sum(v)") == ["x,y", "4,2"]


@pytest.mark.parametrize("table", ["k, v\n", "k, v\n, 1\n"])
def test_without_rows_and_staying_columns(table):
    assert pivoted(table, "pivot k: sum(v)") == [""]


def test_without_rows_the_staying_columns_remain():
    assert pivoted("g, k\n", "pivot k: count()") == ["g"]


def test_calculation_on_the_pivot_column():
    table = "g, k\na, 2\na, 2\nb, 1\n"
    assert pivoted(table, "pivot k: sum(k)") == ["g,1,2", "a,,4", "b,1,"]


def test_order_of_the_new_columns():
    table = "k\nb\n10\nA\n9\n-1.50\n9.0\n"
    lines = pivoted(table, "pivot k: count()")
    assert lines == ["-1.5,9,10,A,b", "1,2,1,1,1"]


def test_texts_that_look_like_numbers_keep_their_form():
    table = 'k\n"007"\n"1.500"\n2.500\n'
    lines = pivoted(table, "pivot k: count()")
    assert lines == ["2.5,007,1.500", "1,1,1"]


def test_names_are_kept_by_later_stages():
    table = 'g, k\na, "007"\n'
    stages = "pivot k: count() | save u"
    out = run(f"table t\n{table}end\nfrom t | {stages}\nfrom u\n")
    assert out == ("g,007\na,1\n\n", 0)


def test_names_are_quoted_when_printed():
    table = 'k\n"a,b"\n" c"\n'
    assert pivoted(table, "pivot k: count()") == ['" c","a,b"', "1,1"]


def test_new_columns_can_be_used():
    stages = "pivot quarter: sum(amount) | where q2 is missing | select q1"
    out = run(f"{SALES}from sales | {stages}\n")
    assert out == ("Q1\n7\n\n", 0)


@pytest.mark.parametrize(
    "table, name",
    [
        ("g, k\na, g\n", "g"),
        ("g, k\na, G\n", "G"),
        ("k\nq\nQ\n", "q"),
        ("k\n1.001\n1.002\n", "1"),
        ('k\n7\n"7"\n', "7"),
    ],
)
def test_duplicate_columns(table, name):
    out, code = run(f"table t\n{table}end\nfrom t | pivot k: count()\n")
    line = table.count("\n") + 3
    assert (out, code) == (
        f"error line {line}: duplicate column {name}\n\n",
        1,
    )


REFUSED = [
    ("pivot x: sum(y)", "unknown column x"),
    ("pivot quarter: sum(y)", "unknown column y"),
    ("pivot quarter: sum(shop)", "not a number: north"),
    ("pivot amount: average(quarter)", "not a number: Q2"),
    ("pivot", "bad query"),
    ("pivot quarter", "bad query"),
    ("pivot quarter:", "bad query"),
    ("pivot : count()", "bad query"),
    ("pivot quarter count()", "bad query"),
    ("pivot quarter, shop: count()", "bad query"),
    ("pivot quarter: count() as n", "bad query"),
    ("pivot quarter: count(), sum(amount)", "bad query"),
    ("pivot quarter: count(amount)", "bad query"),
    ("pivot quarter: sum()", "bad query"),
    ("pivot quarter: amount", "bad query"),
    ("pivot quarter: sum(amount) + 1", "bad query"),
]


@pytest.mark.parametrize("stage, reason", REFUSED)
def test_refused_stage(stage, reason):
    result = run(f"{SALES}from sales | {stage}\n")
    assert result == (f"error line 8: {reason}\n\n", 1)


def test_pivot_can_name_a_column():
    assert pivoted("pivot\nx\n", "pivot pivot: count()") == ["x", "1"]
