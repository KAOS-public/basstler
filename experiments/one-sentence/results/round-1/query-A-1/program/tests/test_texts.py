"""`&`, `upper`, `lower` and `length`."""
import pytest

from test_main import run

TABLE = (
    "table t\n"
    "name, city, price, n, none\n"
    "Ann, Rome, 3.50, 4,\n"
    "end\n"
)


def assert_value(calculation, expected):
    text = TABLE + f"from t | let r = {calculation} | select r\n"
    assert run(text) == (0, f"r\n{expected}\n\n")


def assert_fails(stages, message):
    text = TABLE + f"from t | {stages}\n"
    assert run(text) == (1, f"error line 5: {message}\n\n")


VALUES = [
    ('name & " from " & city', "Ann from Rome"),
    ('"No. " & n + 1', "No. 5"),
    ('n - 1 & "x"', "3x"),
    ('n & n * 2', "48"),
    ('1 & 2', "12"),
    ('n &-2', "4-2"),
    ('n & -2', "4-2"),
    ('(name) -0 & city', None),
    ('price & "x"', "3.5x"),
    ('1 / 3 & "x"', "0.33x"),
    ('"a,b" & """"', '"a,b"""'),
    ('"&" & "("', "&("),
    ("upper(name & city)", "ANNROME"),
    ("lower(name & city)", "annrome"),
    ('upper("straße")', "STRASSE"),
    ('length(upper("ß"))', "2"),
    ('lower("ÄÖ")', "äö"),
    ("upper(price)", "3.5"),
    ("length(price)", "3"),
    ("length(name) + 1", "4"),
    ('length("  ")', "2"),
    ("length(lower((name))) * (n + length(city))", "24"),
    ('upper(name) & lower(city)', "ANNrome"),
    ("upper(length(upper(name)) & city)", "3ROME"),
    ('name & none', ""),
    ('none & name', ""),
    ('name & ""', ""),
    ("upper(none)", ""),
    ("lower(none)", ""),
    ("length(none)", ""),
    ('length("")', ""),
]


@pytest.mark.parametrize("calculation, expected", VALUES)
def test_values(calculation, expected):
    if expected is None:
        assert_fails(f"let r = {calculation}", "not a number: Ann")
    else:
        assert_value(calculation, expected)


ERRORS = [
    ("let x = (1 & 2) + 1", "not a number: 12"),
    ("let x = upper(1) + 1", "not a number: 1"),
    ("let x = lower(price) * 1", "not a number: 3.5"),
    ("let x = 1 & 2 | let y = x + 1", "not a number: 12"),
    ("let x = 1 & 2 | group name: sum(x) as s", "not a number: 12"),
    ("let x = upper(y)", "unknown column y"),
    ("let x = upper()", "bad query"),
    ("let x = upper(name", "bad query"),
    ("let x = upper name", "bad query"),
    ("let x = upper(name, city)", "bad query"),
    ("let x = UPPER(name)", "bad query"),
    ("let x = size(name)", "bad query"),
    ("let x = name &", "bad query"),
    ("let x = & name", "bad query"),
    ("let x = name && city", "bad query"),
]


@pytest.mark.parametrize("stages, message", ERRORS)
def test_errors(stages, message):
    assert_fails(stages, message)


CONDITIONS = [
    'name & city = "AnnRome"',
    '"AnnRome" = name & city',
    'upper(name) = "ANN"',
    '(upper(name)) = "ANN"',
    '((length(name) + 1) & "!") != 4',
    'not length(name) > 3 and (lower(city) = "rome")',
    "upper(none) is missing",
    "1 & 2 != 12",
]


@pytest.mark.parametrize("condition", CONDITIONS)
def test_where(condition):
    text = TABLE + f"from t | where {condition} | select name\n"
    assert run(text) == (0, "name\nAnn\n\n")


def test_function_names_are_still_column_names():
    text = (
        "table t\nupper, lower, length, not\na, B, 3, x\nend\n"
        "from t | let r = upper(upper) & lower(lower) & length(length) & upper"
        " | where not & length = \"x3\" | select r\n"
    )
    assert run(text) == (0, "r\nAb1a\n\n")


def test_long_and_deep_calls():
    assert_value("upper(" * 5000 + "name" + ")" * 5000, "ANN")
    assert_value(" & ".join(["n"] * 5000), "4" * 5000)
