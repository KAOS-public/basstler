"""Dividing by zero gives a missing value."""

import pytest

from test_main import run

TABLE = """table t
name,amount,gap
Ann,3,
end
"""


def test_example():
    text = "table sales\nitem, price, amount\npen, 6, 3\ncap, 8, 0\nend\n"
    out = run(text + "from sales | let each = price / amount\n")
    assert out == ("item,price,amount,each\npen,6,3,2\ncap,8,0,\n\n", 0)


@pytest.mark.parametrize(
    "calculation",
    [
        "amount / 0",
        "amount / 0.00",
        "amount / -0",
        "0 / 0",
        "amount / (amount - amount)",
        "gap / 0",
        "amount / 0 + 1",
        "1 / (amount / 0)",
        'amount / 0 & "x"',
        "length(amount / 0)",
    ],
)
def test_result_is_missing(calculation):
    out = run(TABLE + f"from t | let c = {calculation} | select c\n")
    assert out == ("c\n\n\n", 0)


@pytest.mark.parametrize(
    "condition",
    ["amount / 0 = 1", "amount / 0 != 1", "amount / 0 is not missing"],
)
def test_where_goes_on_with_a_missing_value(condition):
    out = run(TABLE + f"from t | where {condition}\n")
    assert out == ("name,amount,gap\n\n", 0)


def test_group_leaves_the_missing_result_out():
    text = "table t\na,b\n6,3\n8,0\nend\n"
    query = "from t | let c = a / b | group c: count() as n\n"
    assert run(text + query) == ("c,n\n2,1\n,1\n\n", 0)


@pytest.mark.parametrize(
    "calculation, text",
    [("name / 0", "Ann"), ('amount / 0 / "q"', "q"), ('"q" / (1 - 1)', "q"), ('amount / "0"', "0")],
)
def test_texts_are_still_errors(calculation, text):
    out = run(TABLE + f"from t | let c = {calculation}\n")
    assert out == (f"error line 5: not a number: {text}\n\n", 1)
