"""`&`, `upper`, `lower` and `length`."""

import pytest

from test_main import run as run_queries

TABLE = """table t
name, city, price, n
Ann, Oslo, 3.50, 1
straße, , -0.001, 2
end
"""


def ask_table(query):
    return run_queries(TABLE + query + "\n")


def error(message):
    return f"error line 6: {message}\n\n", 1


def value_in_first_row(calculation):
    out, code = ask_table(f"from t | first 1 | let r = {calculation} | select r")
    assert code == 0, out
    _, value, *_ = out.split("\n")
    return value


CALCULATIONS = [
    ('name & " from " & city', "Ann from Oslo"),
    ('"No. " & n + 1', "No. 2"),
    ('n + 1 & "."', "2."),
    ("2 * 3 & 10 - 4", "66"),
    ('("a" & "b") & ("c" & "d")', "abcd"),
    ("1&-2", "1-2"),
    ('price & "x"', "3.5x"),
    ('1 / 3 & ""', ""),
    ('1 / 3 & "x"', "0.33x"),
    ('007 & "|" & -0.001', "7|0"),
    ('"007" & 1.005', "0071.01"),
    ('"a,b" & 1', '"a,b1"'),
    ("upper(name & city)", "ANNOSLO"),
    ('upper ( "ß" )', "SS"),
    ('lower("ÄB" & "C")', "äbc"),
    ("upper(price)", "3.5"),
    ("lower(007)", "7"),
    ("length(price)", "3"),
    ('length("ß ,""")', "4"),
    ('length(upper("ß"))', "2"),
    ("length(1 / 3)", "4"),
    ("length(name) + 1", "4"),
    ("length(name) -2", "1"),
    ('length(name) * (length(city) - 1) & "!"', "9!"),
    ("upper(lower(upper(name)))", "ANN"),
    ('name & ""', ""),
    ('"" & name', ""),
    ('upper("")', ""),
    ('lower("")', ""),
    ('length("")', ""),
    ("lower(" * 3000 + "name" + ")" * 3000, "ann"),
    ("length(" + "(" * 3000 + "name" + ")" * 3001, "3"),
]


@pytest.mark.parametrize("calculation, result", CALCULATIONS)
def test_text_calculations(calculation, result):
    assert value_in_first_row(calculation) == result


STAGES_AND_OUTPUTS = [
    ('where name & city = "AnnOslo" | select n', "n\n1\n"),
    ('where (upper(name)) = "STRASSE" | select n', "n\n2\n"),
    ('where not (length(name) < 4 or city & "" = "x") | select n', "n\n2\n"),
    ("where name & city is missing | select n", "n\n2\n"),
    ('where 1 & 2 = "12" | first 1 | select n', "n\n1\n"),
    ("where 1 & 2 = 12 | select n", "n\n"),
    ("where upper(n) = 1 | select n", "n\n"),
    ('let x = lower(n) | where x = "1" | select n', "n\n1\n"),
    ("let x = length(name) | where x = 3 | select n", "n\n1\n"),
]


@pytest.mark.parametrize("stages, out", STAGES_AND_OUTPUTS)
def test_where_and_kinds(stages, out):
    assert ask_table(f"from t | {stages}") == (out + "\n", 0)


ERRORS = [
    ("let x = (1 & 2) + 1", "not a number: 12"),
    ("let x = upper(n) * 2", "not a number: 1"),
    ('let x = name & "a" + 1', "not a number: a"),
    ('let x = length("a" + 1) & 1 / 0', "not a number: a"),
    ("let x = upper(a & b)", "unknown column a"),
]


@pytest.mark.parametrize("stages, message", ERRORS)
def test_errors(stages, message):
    assert ask_table(f"from t | {stages}") == error(message)


BAD_STAGES = [
    "let x = 1 &",
    "let x = & 1",
    "let x = 1 && 2",
    "let x = upper",
    "let x = upper name",
    "let x = upper()",
    "let x = upper(name",
    "let x = upper(name))",
    "let x = upper(name, city)",
    "let x = upper(n = 1)",
    "let x = Upper(name)",
    "let upper = 1",
    "let lower = 1",
    "let length = 1",
    "select length",
    "where upper(name = city)",
]


@pytest.mark.parametrize("stage", BAD_STAGES)
def test_bad_query(stage):
    assert ask_table(f"from t | {stage}") == error("bad query")
