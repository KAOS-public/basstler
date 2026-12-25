import pytest

from test_let import calculated, failed, printed, table
from test_main import run


def test_example():
    text = "table sales\nitem, price, amount\npen, 6, 3\ncap, 8, 0\nend\n"
    query = "from sales | let each = price / amount\n"
    assert run(text + query) == printed("item,price,amount,each", "pen,6,3,2", "cap,8,0,")


@pytest.mark.parametrize(
    "calculation",
    [
        "a / 0",
        "a / 0.00",
        "a / -0",
        "a / (b - b)",
        "a / (b * 0)",
        "a / (1 / 3 * 3 - 1)",
        "0 / 0",
        "m / 0",
        "a / 0 + 1",
        "1 - a / 0",
        "a / 0 * 0",
        "a / (a / 0)",
        "a / 0 & b",
        "length(a / 0)",
        "upper(a / 0)",
    ],
)
def test_the_quotient_is_missing(calculation):
    assert calculated(calculation) == ""


@pytest.mark.parametrize(
    "calculation, expected",
    [("0 / a", "0"), ("a / 0.001", "6000")],
)
def test_only_dividing_by_zero_gives_no_value(calculation, expected):
    assert calculated(calculation) == expected


@pytest.mark.parametrize(
    "calculation",
    ['"x" / 0', '"x" / 0.00', '"x" / (a - a)', 'a / 0 + "x"', '"x" + a / 0'],
)
def test_texts_are_still_errors(calculation):
    text = table("a", "6")
    query = f"from t | let q = {calculation}\n"
    assert run(text + query) == failed("not a number: x", text)


def test_a_text_divided_by_a_column_of_zeros():
    text = table("a, b", "x, 0")
    assert run(f"{text}from t | let q = a / b\n") == failed("not a number: x", text)


def test_the_query_goes_on():
    text = table("n, d", "a, 0", "b, 2", "c, 4")
    query = "from t | let q = 8 / d | sort q | select n, q\n"
    assert run(text + query) == printed("n,q", "c,2", "b,4", "a,")


@pytest.mark.parametrize(
    "condition, names",
    [
        ("8 / d = 1 / 0", []),
        ("8 / d != 0", ["b"]),
        ("8 / d is missing", ["a"]),
        ("8 / d is not missing", ["b"]),
        ("not 8 / d = 4", ["a"]),
    ],
)
def test_conditions(condition, names):
    text = table("n, d", "a, 0", "b, 2")
    query = f"from t | where {condition} | select n\n"
    assert run(text + query) == printed("n", *names)


def test_summaries_of_a_missing_quotient():
    text = table("g, d", "x, 0", "x, 2")
    stages = "let q = 8 / d | group g: sum(q) as s, max(q) as h, count() as n"
    assert run(f"{text}from t | {stages}\n") == printed("g,s,h,n", "x,,4,2")
