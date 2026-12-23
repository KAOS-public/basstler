"""The stage `pivot`."""

import pytest

from test_main import run

SALES = """table sales
shop, Quarter, amount
Oslo, Q2, 5
Rome, Q1, 7
Oslo, Q1, 1
Oslo, Q2, 2
Bern, , 100
, Q1, 4
Rome, Q1,
end
"""


def ask(query, table=SALES):
    return run(table + query + "\n")


def error(message, line=11):
    return f"error line {line}: {message}\n\n", 1


def test_example():
    out = "shop,Q1,Q2\nOslo,1,7\nRome,7,\n,4,\n\n"
    assert ask("from sales | pivot quarter: sum(amount)") == (out, 0)


def test_count_keeps_all_other_columns():
    # `amount` stays, as `count()` does not name it.
    rows = "Oslo,5,,1\nRome,7,1,\nOslo,1,1,\nOslo,2,,1\n,4,1,\nRome,,1,\n"
    query = "from sales | pivot quarter: count()"
    assert ask(query) == (f"shop,amount,Q1,Q2\n{rows}\n", 0)


@pytest.mark.parametrize(
    "function, rows",
    [
        ("average", "Oslo,1,3.5\nRome,7,\n,4,\n"),
        ("min", "Oslo,1,2\nRome,7,\n,4,\n"),
        ("max", "Oslo,1,5\nRome,7,\n,4,\n"),
    ],
)
def test_functions(function, rows):
    query = f"from sales | pivot QUARTER: {function}(Amount)"
    assert ask(query) == (f"shop,Q1,Q2\n{rows}\n", 0)


def test_count_of_missing_values_and_without_rows():
    query = "from sales | select shop, quarter | pivot quarter: count()"
    out = "shop,Q1,Q2\nOslo,1,2\nRome,2,\n,1,\n\n"
    assert ask(query) == (out, 0)


def test_calculation_over_the_pivoted_column_itself():
    query = "from sales | select quarter | pivot quarter: max(quarter)"
    assert ask(query) == ("Q1,Q2\nQ1,Q2\n\n", 0)


def test_columns_are_ordered_and_named_as_shown():
    table = 'table t\nv\nb\n10\n9.50\n"x, y"\n-1.005\n"007"\nZ\nend\n'
    out = '-1.01,9.5,10,007,Z,b,"x, y"\n1,1,1,1,1,1,1\n\n'
    assert ask("from t | pivot v: count()", table) == (out, 0)


def test_new_columns_can_be_used_later():
    query = "from sales | pivot quarter: sum(amount) | where q1 > 3 | select shop, q1"
    assert ask(query) == ("shop,Q1\nRome,7\n,4\n\n", 0)


def test_results_stay_exact():
    table = "table t\nq, v\na, 1\nb, 3\nend\n"
    query = (
        "from t | let w = v / 3 | select q, w | pivot q: sum(w) "
        "| let s = a * 3 + b | select s"
    )
    assert ask(query, table) == ("s\n2\n\n", 0)


def test_no_rows():
    query = "from sales | where 1 = 2 | pivot quarter: sum(shop)"
    assert ask(query) == ("amount\n\n", 0)


def test_no_rows_and_no_columns_stay():
    query = "from sales | where 1 = 2 | select quarter | pivot quarter: count()"
    assert ask(query) == ("\n\n", 0)


def test_dropped_rows_cause_no_error():
    table = "table t\nq, v\n, x\na, 1\nend\n"
    assert ask("from t | pivot q: sum(v)", table) == ("a\n1\n\n", 0)


@pytest.mark.parametrize(
    "values, name",
    [
        (["1.001", "1.002"], "1"),
        (["7", '"7"'], "7"),
        (["a", "A"], "a"),
        (["a", "Shop"], "Shop"),
    ],
)
def test_duplicate_column_goes_before_errors_in_values(values, name):
    rows = "".join(f"s, {value}, x\n" for value in values)
    table = f"table t\nshop, q, v\n{rows}end\n"
    query = "from t | pivot q: sum(v)"
    assert ask(query, table) == error(f"duplicate column {name}", 6)


@pytest.mark.parametrize(
    "stage, message",
    [
        ("pivot x: sum(y)", "unknown column x"),
        ("pivot quarter: sum(Y)", "unknown column Y"),
        ("pivot quarter: sum(shop)", "not a number: Oslo"),
    ],
)
def test_errors(stage, message):
    assert ask(f"from sales | {stage}") == error(message)


@pytest.mark.parametrize(
    "stage",
    [
        "pivot",
        "pivot quarter",
        "pivot quarter:",
        "pivot : count()",
        "pivot quarter count()",
        "pivot shop, quarter: count()",
        "pivot quarter: count() as n",
        "pivot quarter: count(), count()",
        "pivot quarter: amount",
        "pivot quarter: sum(amount + 1)",
        "let pivot = 1",
    ],
)
def test_bad_query(stage):
    assert ask(f"from sales | {stage}") == error("bad query")
