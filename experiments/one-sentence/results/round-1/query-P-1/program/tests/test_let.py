import pytest
from test_main import run

SALES = (
    "table sales\nwho, price, amount\n" "Ann, 3, 2\nBo, 1.5, 4\nCy, , 1\nend\n"
)
ONE = "table t\na, b\n6, 3\nend\n"


def test_let_example():
    query = "from sales | let total = (price + 2) * amount\n"
    expected = "who,price,amount,total\nAnn,3,2,10\nBo,1.5,4,14\nCy,,1,\n\n"
    assert run(SALES + query) == (expected, 0)


def result(calculation, stages=""):
    """Returns the shown value of the calculation in a row with a=6, b=3."""
    query = f"from t | let x = {calculation}{stages} | select x\n"
    out, code = run(ONE + query)
    assert code == 0, out
    return out.split("\n")[1]


@pytest.mark.parametrize(
    "calculation, expected",
    [
        ("a", "6"),
        ("2 + 3 * 4", "14"),
        ("2 * 3 + 4", "10"),
        ("(2 + 3) * 4", "20"),
        ("10 - 4 - 3", "3"),
        ("24 / 4 / 2", "3"),
        ("24 / 4 * 2", "12"),
        ("2 * (3 + (4 - 1) * 2) - 1", "17"),
        ("((a))", "6"),
        ("a -2", "4"),
        ("a-2", "4"),
        ("a - -2", "8"),
        ("a--2", "8"),
        ("a*-2", "-12"),
        ("(a) -2", "4"),
        ("2-1", "1"),
        ("-2-2", "-4"),
        ("(-2)", "-2"),
        ("a -2.5 * 2", "1"),
        ('"x"', "x"),
        ('"1.500"', "1.500"),
        ('""', ""),
        ("1 / 8", "0.13"),
        ("-1 / 8", "-0.13"),
        ("-1 / 1000", "0"),
        ("1 / 3 * 3", "1"),
        ("0.1 + 0.2", "0.3"),
        ("1" * 40 + " + 0.005", "1" * 40 + ".01"),
        ("9" * 5000 + " + 1", "1" + "0" * 5000),
        ("1" + " + 1" * 3000, "3001"),
        ("(" * 3000 + "1" + ")" * 3000, "1"),
    ],
)
def test_calculations(calculation, expected):
    assert result(calculation) == expected


@pytest.mark.parametrize(
    "stages",
    [
        " | where x * 3 = 1",
        " | where x > 0.33 | where x < 0.34",
        " | let y = x * 3 | where y = 1",
    ],
)
def test_later_stages_use_exact_values(stages):
    assert result("1 / 3", stages) == "0.33"


def test_quoted_number_stays_a_text():
    query = 'from t | let x = "7" | where x = "7" | where x != 7 | select x\n'
    assert run(ONE + query) == ("x\n7\n\n", 0)


@pytest.mark.parametrize(
    "condition",
    [
        "a * 2 > 10",
        "10 < a * 2",
        "a -3 = b",
        "(a - b) * 2 = a",
        "a + b is not missing",
    ],
)
def test_where_takes_calculations(condition):
    out = run(f"{ONE}from t | where {condition}\n")
    assert out == ("a,b\n6,3\n\n", 0)


@pytest.mark.parametrize(
    "stage",
    [
        "let",
        "let x",
        "let x =",
        "let x 1",
        "let 1 = 1",
        "let from = 1",
        "Let x = 1",
        "let x = -a",
        "let x = -(1)",
        "let x = - 2",
        "let x = a - - 2",
        "let x = a---2",
        "let x = +2",
        "let x = 1 +",
        "let x = 1 2",
        "let x = a 2",
        "let x = (1",
        "let x = 1)",
        "let x = ()",
        "let x = (1))",
        "let x = 2 (3)",
        "let x = 1 = 1",
        "let x = 1 % 2",
        "let x = a is missing",
        "where (a = 1) = 1",
        "where -a = 1",
        "sort a -2",
    ],
)
def test_bad_calculation(stage):
    out = run(f"{ONE}from t | {stage}\n")
    assert out == ("error line 5: bad query\n\n", 1)


@pytest.mark.parametrize(
    "stage, complaint",
    [
        ("let x = who + 1", "not a number: Ann"),
        ("let x = 1 + who", "not a number: Ann"),
        ('let x = who * "b"', "not a number: Ann"),
        ('let x = "" + "1.500"', "not a number: 1.500"),
        ('let x = "t" - ""', "not a number: t"),
        ('let x = "t" / 0', "not a number: t"),
        ('let x = 1 / 0 + "t"', "not a number: t"),
        ('let x = "t" + 1 / 0', "not a number: t"),
        ('let x = 0 / "t"', "not a number: t"),
        ('let x = "t" / (1 - 1)', "not a number: t"),
        ('let x = "t" / ""', "not a number: t"),
        ('let x = "" / "t"', "not a number: t"),
        ('let x = "0" / 0', "not a number: 0"),
        ('let x = 1 / "0"', "not a number: 0"),
        ('let x = "l" + 1 + 1 / 0', "not a number: l"),
        ('let x = "" + ("r" + 1)', "not a number: r"),
        ("where who + 1 > 0", "not a number: Ann"),
        ("let x = y + z", "unknown column y"),
        ("let x = who + 1 + z", "unknown column z"),
        ("let WHO = 1", "duplicate column WHO"),
        ("let x = 1 | let X = 2", "duplicate column X"),
    ],
)
def test_calculation_errors(stage, complaint):
    out = run(f"{SALES}from sales | {stage}\n")
    assert out == (f"error line 7: {complaint}\n\n", 1)


def test_no_rows_no_calculation_errors():
    out = run('table t\na\nend\nfrom t | let x = "t" + 1\n')
    assert out == ("a,x\n\n", 0)


def test_missing_divisor_gives_missing():
    assert result('1 / ""') == ""


def test_division_by_zero_gives_missing_and_goes_on():
    text = "table sales\nitem, price, amount\npen, 6, 3\ncap, 8, 0\nend\n"
    out = run(f"{text}from sales | let each = price / amount\n")
    assert out == ("item,price,amount,each\npen,6,3,2\ncap,8,0,\n\n", 0)


@pytest.mark.parametrize(
    "calculation",
    [
        "1 / 0",
        "0 / 0",
        "1 / 0.00",
        "1 / -0",
        "1 / (2 - 2)",
        '"" / 0',
        "1 / 0 + 1",
        "2 * (1 / 0)",
        "1 / (1 / 0)",
        '1 / 0 & "a"',
        "length(1 / 0)",
    ],
)
def test_outcome_of_division_by_zero_is_missing(calculation):
    assert result(calculation) == ""


def test_tiny_divisor_is_not_zero():
    assert result("1 / 0.001") == "1000"
