"""The `let` stage, and calculations in `where`."""
import pytest

from test_main import assert_answer, assert_error, run

SALES = "table sales\nitem, price, amount\nAnn, 3, 4\nBo, , 2\nend\n"


def answer_of(query, table=SALES):
    code, output = run(table + query + "\n")
    assert code == 0, output
    return output.splitlines()[:-1]


def assert_value(calculation, expected):
    table = "table t\na, b\n7, 2\nend\n"
    lines = answer_of(f"from t | let c = {calculation} | select c", table)
    assert lines == ["c", expected]


def test_example():
    query = "from sales | let total = (price + 2) * amount"
    lines = ["item,price,amount,total", "Ann,3,4,20", "Bo,,2,"]
    assert answer_of(query) == lines


@pytest.mark.parametrize(
    "calculation, expected",
    [
        ("a", "7"),
        ("-2", "-2"),
        ("((a))", "7"),
        ("a + b * 3", "13"),
        ("(a + b) * 3", "27"),
        ("a - b - 1", "4"),
        ("a / b / 7", "0.5"),
        ("a / b * 2", "7"),
        ("a - b * 2 + 1", "4"),
        ("a * (b - (1 + 1)) + 1", "1"),
        ("a -2", "5"),
        ("a-2", "5"),
        ("7 -2 * 3", "1"),
        ("(a) -2", "5"),
        ("a - -2", "9"),
        ("a --2", "9"),
        ("a * -2", "-14"),
        ("(-2)", "-2"),
        ("1 / 3", "0.33"),
        ("2 / 3", "0.67"),
        ("1 / 8", "0.13"),
        ("-1 / 8", "-0.13"),
        ("-1 / 1000", "0"),
        ("1 / 3 * 3", "1"),
        ('""', ""),
        ('a + ""', ""),
        ('"" / b', ""),
    ],
)
def test_calculations(calculation, expected):
    assert_value(calculation, expected)


def test_long_and_deep_calculations():
    assert_value(" + ".join(["1"] * 5000), "5000")
    assert_value("(" * 5000 + "a" + ")" * 5000, "7")


def test_large_numbers_stay_exact():
    big = "1" + "0" * 5000
    assert_value(f"{big} + 1 - {big}", "1")
    assert_value(big, big)


def test_results_are_not_rounded_before_later_use():
    query = "from people | let x = 1 / 3 | where x * 3 = 1 | select x"
    assert_answer(query, "x", "0.33", "0.33")


def test_a_quoted_number_stays_a_text():
    query = 'from people | let x = "5" | where x = "5" | select x'
    assert_answer(query, "x", "5", "5")
    assert_error('from people | let x = "5" | let y = x + 1', "not a number: 5")


@pytest.mark.parametrize(
    "condition, names",
    [
        ("age * 2 > 60", ["Ann"]),
        ("60 < age + age", ["Ann"]),
        ("(age - 1) / 2 = 12", ["Bo"]),
        ("age -25 = 0", ["Bo"]),
        ('age + "" is missing', ["Ann", "Bo"]),
        ("(age) is not missing", ["Ann", "Bo"]),
    ],
)
def test_where_takes_calculations(condition, names):
    query = f"from people | where {condition} | select name"
    assert_answer(query, "name", *names)


@pytest.mark.parametrize(
    "stage",
    [
        "let",
        "let x",
        "let x =",
        "let x 1",
        "let 1 = 1",
        "let from = 1",
        "let x = -age",
        "let x = - 2",
        "let x = -(2)",
        "let x = 1 - - 2",
        "let x = +2",
        "let x = 1 +",
        "let x = (1",
        "let x = 1)",
        "let x = ()",
        "let x = (1))",
        "let x = 1 2",
        "let x = 2a",
        "let x = 1 = 1",
        "where -age > 1",
        "where age > - 2",
    ],
)
def test_bad_calculation(stage):
    assert_error(f"from people | {stage}", "bad query")


@pytest.mark.parametrize(
    "stages, message",
    [
        ("let x = name + 1", "not a number: Ann"),
        ("let x = 1 + name", "not a number: Ann"),
        ('let x = name + "z"', "not a number: Ann"),
        ('let x = "" + name', "not a number: Ann"),
        ("let x = name / 0", "not a number: Ann"),
        ('let x = "z" / 0', "not a number: z"),
        ('let x = 0 / "z"', "not a number: z"),
        ('let x = 1 / 0 + ("z" + 1)', "not a number: z"),
        ('let x = ("z" + 1) + 1 / 0', "not a number: z"),
        ('let x = "z" + 1 / 0', "not a number: z"),
        ("where name * 1 > 0", "not a number: Ann"),
        ("let x = y + z", "unknown column y"),
        ("let x = 1 / 0 + y", "unknown column y"),
        ("let Age = 1", "duplicate column Age"),
        ("let x = x", "unknown column x"),
        ("let x = 1 / 0 | pick", "bad query"),
    ],
)
def test_errors(stages, message):
    assert_error(f"from people | {stages}", message)


@pytest.mark.parametrize(
    "calculation",
    [
        "1 / 0",
        "0 / 0",
        "1 / 0.00",
        "1 / -0",
        "age / (age - age)",
        "1 / 0 + 1",
        "2 * (1 / 0)",
        "1 / (1 / 0)",
        '"" / 0',
        '"" + 1 / 0',
        '1 / 0 & "z"',
        "upper(1 / 0)",
    ],
)
def test_dividing_by_zero_is_missing(calculation):
    query = f"from people | let x = {calculation} | where x is missing | select name"
    assert_answer(query, "name", "Ann", "Bo")


def test_the_query_goes_on_after_dividing_by_zero():
    table = "table sales\nitem, price, amount\npen, 6, 3\ncap, 8, 0\nend\n"
    query = "from sales | let each = price / amount"
    expected = ["item,price,amount,each", "pen,6,3,2", "cap,8,0,"]
    assert answer_of(query, table) == expected


def test_no_rows_means_nothing_to_calculate():
    query = "from t | let b = a / 0"
    assert answer_of(query, "table t\na\nend\n") == ["a,b"]
