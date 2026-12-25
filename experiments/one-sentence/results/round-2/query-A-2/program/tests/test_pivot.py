"""The stage `pivot`."""

import pytest

from test_main import run

SALES = """table sales
shop,quarter,amount
North,Q2,5
South,Q1,3
North,Q1,1
North,Q2,2
West,,9
East,Q1,
end
"""


def check(text, query, *lines):
    printed = "".join(f"{line}\n" for line in lines)
    assert run(f"{text}{query}\n") == (printed + "\n", 0)


def check_sales(stages, *lines):
    check(SALES, f"from sales | {stages}", *lines)


def test_example():
    check_sales(
        "pivot quarter: sum(amount)",
        "shop,Q1,Q2",
        "North,1,7",
        "South,3,",
        "East,,",
    )


@pytest.mark.parametrize(
    "calculation, north",
    [
        ("average(amount)", "North,1,3.5"),
        ("min(amount)", "North,1,2"),
        ("max(amount)", "North,1,5"),
    ],
)
def test_other_calculations(calculation, north):
    check_sales(
        f'where shop = "North" | pivot quarter: {calculation}', "shop,Q1,Q2", north
    )


def test_count_keeps_the_other_columns_and_is_missing_without_rows():
    check_sales(
        "select shop, quarter | pivot quarter: count()",
        "shop,Q1,Q2",
        "North,1,2",
        "South,1,",
        "East,1,",
    )


def test_missing_is_a_value_of_the_columns_that_stay():
    text = "table t\na,b,k,v\n1,,x,1\n1.0,,y,2\n,1,x,3\n,1,x,4\nend\n"
    check(text, "from t | pivot K: sum(V)", "a,b,x,y", "1,,1,2", ",1,7,")


def test_no_columns_stay():
    check_sales(
        "select quarter, amount | pivot quarter: sum(amount)", "Q1,Q2", "4,7"
    )


def test_no_columns_and_no_rows():
    check("table t\nk\n\"\"\nend\n", "from t | pivot k: count()", "")


def test_no_rows():
    check_sales("first 0 | pivot quarter: sum(amount)", "shop")


def test_columns_are_ordered_and_named_by_their_values():
    text = 'table t\nk\nb\n10\n"007"\n9.50\nB2\n-1.005\n"x,y"\n9.5\nend\n'
    check(
        text,
        "from t | pivot k: count()",
        '-1.01,9.5,10,007,B2,b,"x,y"',
        "1,2,1,1,1,1,1",
    )


def test_text_names_stay_as_they_are_in_later_queries():
    text = 'table t\nk\n"1.50"\nend\n'
    check(text, "from t | pivot k: count() | save u\nfrom u", "1.50", "1")


def test_a_column_may_be_picked_and_calculated():
    text = "table t\na,b\n2,x\n1,x\n2,x\nend\n"
    check(text, "from t | pivot a: sum(a)", "b,1,2", "x,1,4")


def test_only_the_first_column_of_a_name_is_named():
    check("table t\nk,K\np,q\nend\n", "from t | pivot k: count()", "K,p", "q,1")


def test_texts_in_dropped_rows_are_not_read():
    check("table t\nk,v\n,no\nx,1\nend\n", "from t | pivot k: sum(v)", "x", "1")


@pytest.mark.parametrize(
    "stage, message",
    [
        ("pivot nope: sum(amount)", "unknown column nope"),
        ("pivot quarter: sum(nope)", "unknown column nope"),
        ("pivot a: sum(b)", "unknown column a"),
        ("first 0 | pivot quarter: max(nope)", "unknown column nope"),
        ("pivot quarter: sum(shop)", "not a number: North"),
        ('let k = "Shop" | pivot k: count()', "duplicate column Shop"),
        (
            'let k = "A" | let j = k | pivot k: count() | pivot j: count()',
            "duplicate column A",
        ),
    ],
)
def test_errors(stage, message):
    out = run(SALES + f"from sales | {stage}\n")
    assert out == (f"error line 10: {message}\n\n", 1)


@pytest.mark.parametrize(
    "values, name",
    [("q\nQ", "q"), ("1.002\n1.001", "1"), ('7\n"7"', "7")],
)
def test_values_with_the_same_name_are_duplicates(values, name):
    out = run(f"table t\nk\n{values}\nend\nfrom t | pivot k: count()\n")
    assert out == (f"error line 6: duplicate column {name}\n\n", 1)


@pytest.mark.parametrize(
    "stage",
    [
        "pivot",
        "pivot quarter",
        "pivot quarter:",
        "pivot : count()",
        "pivot quarter count()",
        "pivot shop, quarter: count()",
        "pivot quarter: count",
        "pivot quarter: count(amount)",
        "pivot quarter: sum()",
        "pivot quarter: median(amount)",
        "pivot quarter: count() as n",
        "pivot quarter: count(), sum(amount)",
    ],
)
def test_bad_query(stage):
    out = run(SALES + f"from sales | {stage}\n")
    assert out == ("error line 10: bad query\n\n", 1)


def test_pivot_is_still_a_column_name():
    check("table t\npivot\n1\nend\n", "from t | pivot pivot: count()", "1", "1")
