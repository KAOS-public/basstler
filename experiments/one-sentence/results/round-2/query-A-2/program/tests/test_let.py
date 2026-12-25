"""The stage `let`, and calculations in `where`."""

import pytest

from test_main import PEOPLE, run

NUMBERS = """table t
a,b
7,2
end
"""

GAPS = """table g
n,x,z
Ann,,0
end
"""


def result(calculation):
    out, code = run(NUMBERS + f"from t | let c = {calculation}\n")
    assert code == 0
    return out.split("\n")[1].removeprefix("7,2,")


def test_example():
    text = "table sales\nprice,amount\n3,4\n1.5,2\nend\n"
    out = run(text + "from sales | let total = (price + 2) * amount\n")
    assert out == ("price,amount,total\n3,4,20\n1.5,2,7\n\n", 0)


@pytest.mark.parametrize(
    "calculation, shown",
    [
        ("a", "7"),
        ("((a))", "7"),
        ("a + b * 3", "13"),
        ("(a + b) * 3", "27"),
        ("a - b - 1", "4"),
        ("a / b / 2", "1.75"),
        ("a / b * 2", "7"),
        ("a - (b - 1)", "6"),
        ("a -2", "5"),
        ("a-2", "5"),
        ("(a) -2", "5"),
        ("2-1", "1"),
        ("a -2 * b", "3"),
        ("a * b -2", "12"),
        ("a - -2", "9"),
        ("a --2", "9"),
        ("a + -2", "5"),
        ("a * -2", "-14"),
        ("-2 * a", "-14"),
        ("(-2)", "-2"),
        ("a+b", "9"),
        ("1 / 3 * 3", "1"),
        ("2 / 3", "0.67"),
        ("0 - 1 / 200", "-0.01"),
        ("0 - 1 / 201", "0"),
        ('"x y"', "x y"),
        ('""', ""),
        ('a + ""', ""),
        (
            "10000000000000000000000000000000 + 0.00000000000000000000000000001"
            " - 10000000000000000000000000000000",
            "0",
        ),
        ("100000000000000000000000000000 + 1", "100000000000000000000000000001"),
    ],
)
def test_calculations(calculation, shown):
    assert result(calculation) == shown


def test_results_stay_exact_in_later_stages():
    query = "from t | let c = 1 / 3 | let d = c * 3 | where d = 1 | where c > 0.333\n"
    assert run(NUMBERS + query) == ("a,b,c,d\n7,2,0.33,1\n\n", 0)


def test_calculated_numbers_sort_with_read_ones():
    text = "table t\nv,n\n3,a\n,b\n1,c\nx,d\nend\n"
    out = run(text + "from t | let w = v | sort w desc | select w\n")
    assert out == ("w\nx\n3\n1\n\n\n", 0)


@pytest.mark.parametrize(
    "condition, kept",
    [
        ("a * 2 > 10", True),
        ("10 < a * b", True),
        ("(a + 1) / b = b * b", True),
        ("a -2 = 5", True),
        ("a - a is missing", False),
        ('a + "" is missing', True),
        ('a + "" != 1', False),
    ],
)
def test_where_takes_calculations(condition, kept):
    row = "7,2\n" if kept else ""
    out = run(NUMBERS + f"from t | where {condition}\n")
    assert out == (f"a,b\n{row}\n", 0)


@pytest.mark.parametrize(
    "stage, message",
    [
        ("let c = n + 1", "not a number: Ann"),
        ("let c = 1 + n", "not a number: Ann"),
        ('let c = n + "Bo"', "not a number: Ann"),
        ('let c = "7" + 1', "not a number: 7"),
        ("let c = x + n", "not a number: Ann"),
        ("let c = n / 0", "not a number: Ann"),
        ('let c = n * 1 + 1 / 0', "not a number: Ann"),
        ('let c = 1 / 0 + n * 1', "not a number: Ann"),
        ('let c = z / z + "q"', "not a number: q"),
        ("where 1 = n * 2", "not a number: Ann"),
        ("where n * 1 is missing", "not a number: Ann"),
        ("let c = n + nope", "unknown column nope"),
        ("let c = c", "unknown column c"),
        ("let N = 1", "duplicate column N"),
    ],
)
def test_errors(stage, message):
    out = run(GAPS + f"from g | {stage}\n")
    assert out == (f"error line 5: {message}\n\n", 1)


def test_missing_sides_give_a_missing_result():
    out = run(GAPS + "from g | let c = x + 1 | let d = z / x\n")
    assert out == ("n,x,z,c,d\nAnn,,0,,\n\n", 0)


def test_no_rows_calculate_nothing():
    out = run("table t\na\nend\nfrom t | let b = 1 / 0\n")
    assert out == ("a,b\n\n", 0)


@pytest.mark.parametrize(
    "stage",
    [
        "let",
        "let c",
        "let c =",
        "let c 1",
        "let c == 1",
        "let 1 = 1",
        "let from = 1",
        "let c = -age",
        "let c = - 2",
        "let c = 1 - - age",
        "let c = -(1)",
        "let c = +2",
        "let c = 1 +",
        "let c = * 2",
        "let c = 1 2",
        "let c = 1 - 2 3",
        "let c = (1",
        "let c = 1)",
        "let c = ()",
        "let c = (1))((1)",
        "let c = 2 (3)",
        "let c = 1 % 2",
        "where age - > 1",
        "where age -2",
        "sort age + 1",
        "select (age)",
    ],
)
def test_bad_query(stage):
    out = run(PEOPLE + f"from people | {stage}\n")
    assert out == ("error line 6: bad query\n\n", 1)


def test_long_and_deeply_nested_calculations():
    assert result("1" + " + 1" * 5000) == "5001"
    assert result("(" * 5000 + "a" + ")" * 5000) == "7"
    assert result("1 + (" * 5000 + "1" + ")" * 5000) == "5001"


def test_very_long_numbers():
    digits = "9" * 5000
    assert result(digits) == digits


def test_let_is_still_a_column_name():
    out = run("table t\nlet\n1\nend\nfrom t | let x = let + 1\n")
    assert out == ("let,x\n1,2\n\n", 0)
