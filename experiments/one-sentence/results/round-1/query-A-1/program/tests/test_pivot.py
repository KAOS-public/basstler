"""The `pivot` stage."""
import pytest

from test_group import assert_error, assert_table

SALES = (
    "table sales\n"
    "shop, quarter, amount\n"
    "North, Q2, 5\n"
    "South, Q1, 7\n"
    "North, Q1, 1\n"
    "North, Q1, 2\n"
    "East, , 100\n"
    "end\n"
)
EMPTY = "table none\nshop, quarter, amount\nend\n"


@pytest.mark.parametrize(
    "calculation, north, south",
    [
        ("sum(amount)", "3,5", "7,"),
        ("average(amount)", "1.5,5", "7,"),
        ("min(amount)", "1,5", "7,"),
        ("max(amount)", "2,5", "7,"),
    ],
)
def test_calculations(calculation, north, south):
    query = f"from sales | pivot quarter: {calculation}"
    assert_table(SALES, query, "shop,Q1,Q2", f"North,{north}", f"South,{south}")


def test_count_leaves_cells_without_rows_missing():
    table = "table t\nshop, quarter\nN, Q2\nS, Q1\nN, Q1\nN, Q1\nend\n"
    query = "from t | pivot quarter: count()"
    assert_table(table, query, "shop,Q1,Q2", "N,2,1", "S,1,")


def test_count_keeps_every_column_but_the_pivoted_one():
    query = "from sales | pivot quarter: count()"
    assert_table(
        SALES,
        query,
        "shop,amount,Q1,Q2",
        "North,5,,1",
        "South,7,1,",
        "North,1,1,",
        "North,2,1,",
    )


def test_kept_columns_keep_their_order_and_missing_is_a_value():
    table = "table t\na, k, v, b\n1, x, 2, \n1, y, 3, \n, x, 4, 1\nend\n"
    query = "from t | pivot K: sum(V)"
    assert_table(table, query, "a,b,x,y", "1,,2,3", ",1,4,")


def test_only_missing_values_give_a_missing_cell():
    table = "table t\ng, k, v\n1, x, \nend\n"
    assert_table(table, "from t | pivot k: sum(v)", "g,x", "1,")


def test_columns_are_smallest_first_and_named_as_shown():
    table = 'table t\nk, v\nb, 1\n10, 2\n2.50, 3\n"3,4", 4\nB2, 5\nend\n'
    query = "from t | pivot k: sum(v)"
    assert_table(table, query, '2.5,10,"3,4",B2,b', "3,2,4,5,1")


def test_no_kept_columns_make_one_row():
    query = "from sales | select quarter, amount | pivot quarter: sum(amount)"
    assert_table(SALES, query, "Q1,Q2", "10,5")


def test_the_pivoted_column_may_be_calculated_with():
    table = "table t\ng, v\na, 2\na, 2\na, 3\nend\n"
    assert_table(table, "from t | pivot v: sum(v)", "g,2,3", "a,4,3")


def test_without_rows_there_are_no_new_columns_and_no_row():
    query = "from none | pivot quarter: sum(amount)"
    assert_table(EMPTY, query, "shop")


def test_without_rows_and_kept_columns_nothing_is_left():
    query = "from none | select quarter | pivot quarter: count()"
    assert_table(EMPTY, query, "")


def test_text_in_dropped_rows_does_not_matter():
    table = "table t\nk, v\n, oops\nx, 1\nend\n"
    assert_table(table, "from t | pivot k: sum(v)", "x", "1")


def test_later_stages_and_save_see_the_new_columns():
    query = (
        "from sales | pivot quarter: sum(amount) | save wide\n"
        "from wide | where Q2 is missing | select shop, q1"
    )
    assert_table(SALES, query, "shop,Q1", "South,7")


@pytest.mark.parametrize(
    "rows, name",
    [
        ("g, a\ng, A", "a"),
        ("g, 1.001\ng, 1.002", "1"),
        ("g, G", "G"),
    ],
)
def test_duplicate_column(rows, name):
    table = f"table t\ng, k\n{rows}\nend\n"
    assert_error(table, "from t | pivot k: count()", f"duplicate column {name}")


@pytest.mark.parametrize("table", [SALES, EMPTY])
@pytest.mark.parametrize(
    "stage, name",
    [("pivot x: sum(y)", "x"), ("pivot quarter: sum(y)", "y")],
)
def test_unknown_column(table, stage, name):
    source = table.split()[1]
    assert_error(table, f"from {source} | {stage}", f"unknown column {name}")


def test_text_is_not_a_number():
    query = "from sales | pivot quarter: sum(shop)"
    assert_error(SALES, query, "not a number: North")


@pytest.mark.parametrize(
    "stage",
    [
        "pivot",
        "pivot quarter",
        "pivot quarter:",
        "pivot : count()",
        "pivot quarter, shop: count()",
        "pivot quarter count()",
        "pivot quarter: count() as n",
        "pivot quarter: count(), count()",
        "pivot quarter: count(amount)",
        "pivot quarter: sum()",
        "pivot quarter: median(amount)",
    ],
)
def test_bad_pivot(stage):
    assert_error(SALES, f"from sales | {stage}", "bad query")
