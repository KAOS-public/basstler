"""Calculations with texts: `&`, `upper`, `lower` and `length`."""

import pytest

from test_main import run

TABLE = """table t
name,city,price,n,quoted,gap
Ann,Rome,3.50,7,"3.50",
end
"""


def check(stages, header, row):
    out = run(TABLE + f"from t | {stages} | select {header}\n")
    assert out == (f"{header}\n{row}\n\n", 0)


@pytest.mark.parametrize(
    "calculation, shown",
    [
        ('name & " from " & city', "Ann from Rome"),
        ("name&city", "AnnRome"),
        ('"No. " & n + 1', "No. 8"),
        ('n - 1 & "x"', "6x"),
        ('n & n * 2', "714"),
        ('(n & 1) & (2 & n)', "7127"),
        ("n & -2", "7-2"),
        ("n -2 & n", "57"),
        ('price & "x"', "3.5x"),
        ('quoted & "x"', "3.50x"),
        ('007 & "x"', "7x"),
        ('1 / 3 & "x"', "0.33x"),
        ('0 - 0.001 & "x"', "0x"),
        ('"a," & "b"', '"a,b"'),
        ("upper(name & city)", "ANNROME"),
        ("lower(name) & upper(city)", "annROME"),
        ('upper("straße")', "STRASSE"),
        ('length(upper("ß"))', "2"),
        ('lower("ÄB")', "äb"),
        ("upper(price)", "3.5"),
        ("lower(007.10)", "7.1"),
        ("length(price)", "3"),
        ("length(quoted)", "4"),
        ("length(2 / 3)", "4"),
        ("length(name) + 1", "4"),
        ("length (name)", "3"),
        ("length(length(name & city)) * 2", "2"),
        ("upper((name)) & ((city))", "ANNRome"),
        ("(length(name) + 1) * 2", "8"),
    ],
)
def test_calculations(calculation, shown):
    check(f"let c = {calculation}", "c", shown)


@pytest.mark.parametrize(
    "calculation",
    [
        'gap & "x"',
        '"x" & gap',
        '"" & name',
        "upper(gap)",
        "lower(gap)",
        "length(gap)",
        'length("")',
    ],
)
def test_missing_values_stay_missing(calculation):
    check(f"let c = {calculation}", "c", "")


@pytest.mark.parametrize(
    "calculation, message",
    [
        ("(1 & 2) + 1", "not a number: 12"),
        ("upper(1) + 1", "not a number: 1"),
        ("lower(1) * 1", "not a number: 1"),
        ('1 & 2 + name', "not a number: Ann"),
        ("length(name / 0)", "not a number: Ann"),
        ("upper(nope)", "unknown column nope"),
    ],
)
def test_errors(calculation, message):
    out = run(TABLE + f"from t | let c = {calculation}\n")
    assert out == (f"error line 5: {message}\n\n", 1)


def test_text_results_stay_texts_in_later_stages():
    out = run(TABLE + "from t | let c = 1 & 2 | let d = c + 1\n")
    assert out == ("error line 5: not a number: 12\n\n", 1)
    check('let c = 1 & 2 | where c > 999 | where c = "12"', "c", "12")


@pytest.mark.parametrize(
    "condition",
    [
        'name & city = "AnnRome"',
        "n & 1 = n & 1",
        "length(name) = 3",
        '(upper(name) = "ANN")',
        '((name) & city) != "x"',
        'not lower(name) = "x"',
        "upper(gap) is missing",
    ],
)
def test_conditions(condition):
    check(f"where {condition}", "name", "Ann")


def test_function_names_and_not_may_still_name_columns():
    text = "table t\nupper,lower,length,not\na,b,c,d\nend\n"
    query = (
        "from t | where not & upper = \"da\" "
        "| let x = upper(upper) & lower & length(length) & length\n"
    )
    out = run(text + query)
    assert out == ("upper,lower,length,not,x\na,b,c,d,Ab1c\n\n", 0)


def test_long_and_deeply_nested_texts():
    check("let c = " + "upper(" * 5000 + "name" + ")" * 5000, "c", "ANN")
    check("let c = length(" + "n & " * 4999 + "n)", "c", "5000")


@pytest.mark.parametrize(
    "stage",
    [
        "let c = upper()",
        "let c = upper(name",
        "let c = upper name",
        "let c = upper(name, city)",
        "let c = UPPER(name)",
        "let c = size(name)",
        "let c = name &",
        "let c = & name",
        "let c = name && city",
        "let c = upper(name = 1)",
        "where upper(name)",
        "where (length(name) = 1",
    ],
)
def test_bad_query(stage):
    out = run(TABLE + f"from t | {stage}\n")
    assert out == ("error line 5: bad query\n\n", 1)
