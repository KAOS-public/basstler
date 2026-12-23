"""The stage `let` and calculations, also in `where`."""

import pytest

from test_main import run

SALES = """table sales
item, price, amount
Ann, 3, 2
pen, 1.5, 4
gap, , 0
end
"""


def ask(query):
    return run(SALES + query + "\n")


def error(message):
    return f"error line 7: {message}\n\n", 1


def test_let_adds_a_column_at_the_right_end():
    out = "item,price,amount,Total\nAnn,3,2,10\npen,1.5,4,14\ngap,,0,\n\n"
    assert ask("from sales | let Total = (price + 2) * amount") == (out, 0)


def first_result(calculation):
    out, code = ask(f"from sales | let r = {calculation} | select r")
    assert code == 0, out
    return out.split("\n")[1]


@pytest.mark.parametrize(
    "calculation, result",
    [
        ("7", "7"),
        ("price", "3"),
        ("item", "Ann"),
        ('" a | b "', '" a | b "'),
        ('""', ""),
        ("1 + 2 * 3", "7"),
        ("2 * 3 + 1", "7"),
        ("(1 + 2) * 3", "9"),
        ("10 - 4 - 3", "3"),
        ("24 / 4 / 2", "3"),
        ("24 / 4 * 2", "12"),
        ("10 - (4 - 3)", "9"),
        ("((price))", "3"),
        ("price -2", "1"),
        ("price-2", "1"),
        ("price - -2", "5"),
        ("price--2", "5"),
        ("(price) -2", "1"),
        ("5 -2 * 3", "-1"),
        ('"" -2', ""),
        ("-2 * -3", "6"),
        ("(-2) - 1", "-3"),
        ("1 / 3", "0.33"),
        ("1 / 3 * 3", "1"),
        ("0 - 1 / 200", "-0.01"),
        ('"" + item', ""),
        ('item * ""', ""),
        ('"" / 0', ""),
        ('1 / ""', ""),
        ("(" * 3000 + "1" + ")" * 3000, "1"),
        ("1" + " + 1" * 3000, "3001"),
        ("1 + (" * 3000 + "1" + ")" * 3000, "3001"),
    ],
)
def test_calculations(calculation, result):
    assert first_result(calculation) == result


@pytest.mark.parametrize(
    "stages, out",
    [
        ("let t = 1 / 3 | where t * 3 = 1 | select item", "item\nAnn\npen\ngap\n"),
        ("let t = 1 / 3 | where t = 0.33 | select item", "item\n"),
        ('let t = "7" | where t = 7 | select item', "item\n"),
        ('let t = "7" | where t = "7" | select t', "t\n7\n7\n7\n"),
        ("let t = price * 2 | sort t | select t", "t\n3\n6\n\n"),
        ("let t = price | let u = t + 1 | select u", "u\n4\n2.5\n\n"),
        ("let t = amount | rename t as n | select N", "n\n2\n4\n0\n"),
        ("where price * 2 > 5 | select item", "item\nAnn\n"),
        ("where 6 = price * amount | select item", "item\nAnn\npen\n"),
        ("where price + 1 is missing | select item", "item\ngap\n"),
        ("where (price) -1 is not missing | select item", "item\nAnn\npen\n"),
        ("where price < amount -1 | select item", "item\npen\n"),
    ],
)
def test_later_stages_and_where(stages, out):
    assert ask(f"from sales | {stages}") == (out + "\n", 0)


def test_let_leaves_the_table_as_it_was():
    out = "item\nAnn\npen\ngap\n\nitem,price,amount\nAnn,3,2\npen,1.5,4\ngap,,0\n\n"
    query = "from sales | let x = 1 | select item\nfrom sales"
    assert ask(query) == (out, 0)


@pytest.mark.parametrize(
    "stage",
    [
        "let",
        "let x",
        "let x =",
        "let x 1",
        "let = 1",
        "let 1 = 1",
        "let let = 1",
        "let x = let",
        "let x == 1",
        "let x = -price",
        "let x = - 2",
        "let x = -(2)",
        "let x = +2",
        "let x = 1 +",
        "let x = * 2",
        "let x = 1 2",
        "let x = 1 - - price",
        "let x = 1 -.5",
        "let x = (1",
        "let x = 1)",
        "let x = (1))",
        "let x = ()",
        "let x = 2 (3)",
        "let x = 1, y = 2",
        "Let x = 1",
        "where price + = 1",
        "select let",
    ],
)
def test_bad_query(stage):
    assert ask(f"from sales | {stage}") == error("bad query")


@pytest.mark.parametrize(
    "stages, message",
    [
        ("let x = item + 1", "not a number: Ann"),
        ("let x = 1 + item", "not a number: Ann"),
        ('let x = "l" + "r"', "not a number: l"),
        ('let x = "7" * 1', "not a number: 7"),
        ('let x = "a" / 0', "not a number: a"),
        # The left side first, and the right one also if the left is missing.
        ('let x = 1 / 0 + ("a" + 1)', "not a number: a"),
        ('let x = ("a" + 1) + 1 / 0', "not a number: a"),
        # Row by row, and within a row from left to right.
        ("where item + 1 = price / 0", "not a number: Ann"),
        ("where item + 1 is missing", "not a number: Ann"),
        # Names go before the duplicate column, and that before values.
        ("let price = x + y", "unknown column x"),
        ("let x = x", "unknown column x"),
        ("let PRICE = item + 1", "duplicate column PRICE"),
        ("where 1 = 2 | let x = y", "unknown column y"),
        ("where 1 = 2 | let item = 1", "duplicate column item"),
        ("let x = item + 1 | select nothing", "not a number: Ann"),
    ],
)
def test_errors(stages, message):
    assert ask(f"from sales | {stages}") == error(message)


def test_no_rows_no_value_errors():
    query = "from sales | where 1 = 2 | let x = item + 1 | select x"
    assert ask(query) == ("x\n\n", 0)


def test_dividing_by_zero_gives_a_missing_value_and_goes_on():
    query = """table sales
item, price, amount
pen, 6, 3
cap, 8, 0
end
from sales | let each = price / amount
"""
    assert run(query) == ("item,price,amount,each\npen,6,3,2\ncap,8,0,\n\n", 0)


@pytest.mark.parametrize(
    "calculation",
    [
        "1 / 0",
        "1 / 0.00",
        "1 / -0",
        "0 / 0",
        "price / (amount - amount)",
        # The missing outcome makes what is worked out from it missing.
        "1 / 0 + 1",
        '"a" + 1 / 0',
        '"" & 1 / 0',
        "upper(1 / 0)",
        # A missing side goes before a text.
        '"a" / ""',
        '1 / 0 / "a"',
    ],
)
def test_dividing_by_zero_is_missing(calculation):
    assert first_result(calculation) == ""


@pytest.mark.parametrize(
    "stages, out",
    [
        ("where price / 0 = 1 | select item", "item"),
        ("where price / 0 != 1 | select item", "item"),
        ("where price / 0 is missing | first 1 | select item", "item\nAnn"),
        ("let x = 1 / (price - 1.5) | sort x | select item", "item\nAnn\npen\ngap"),
        ("let x = 6 / amount | group price: sum(x) as s | first 1", "price,s\n3,3"),
        ("let x = amount / 0 | group amount: sum(x) as s | first 1", "amount,s\n2,"),
    ],
)
def test_query_goes_on_after_dividing_by_zero(stages, out):
    assert ask(f"from sales | {stages}") == (out + "\n\n", 0)


@pytest.mark.parametrize("calculation, text", [('"a" / 0', "a"), ("item / 0", "Ann")])
def test_text_is_checked_before_dividing_by_zero(calculation, text):
    assert ask(f"from sales | let x = {calculation}") == error(f"not a number: {text}")
