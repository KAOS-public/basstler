import pytest
from test_main import run

TABLE = (
    "table t\nname, city, price, n, gone\n"
    'Ann, Rome, 3.50, 4,\n'
    "end\n"
)


def result(calculation):
    """Returns the printed value of the calculation in the only row."""
    out, code = run(f"{TABLE}from t | let x = {calculation} | select x\n")
    lines = out.split("\n")
    assert (code, lines[0]) == (0, "x"), out
    return lines[1]


TEXTS = [
    ('name & " from " & city', "Ann from Rome"),
    ('price & "x"', "3.5x"),
    ("length(price)", "3"),
    ("1 & 2", "12"),
    ('"No. " & n + 1', "No. 5"),
    ('n - 1 & "a" & n * 2', "3a8"),
    ('("a" & "b") & ("c" & "d")', "abcd"),
    ("1 & -2", "1-2"),
    ("1&-2", "1-2"),
    ("n -1 & n-1", "33"),
    ('1 / 3 & "x"', "0.33x"),
    ('-1 / 8 & "|" & 0 - 0.001', "-0.13|0"),
    ('"007" & 007', "0077"),
    ("upper(name & city)", "ANNROME"),
    ("lower(name & city)", "annrome"),
    ('upper("straße")', "STRASSE"),
    ('length(upper("ß"))', "2"),
    ('lower("ÄB")', "äb"),
    ("upper(price)", "3.5"),
    ("lower(2.00)", "2"),
    ("length(1 / 3)", "4"),
    ('length("a,""b")', "4"),
    ("length(name) + 1", "4"),
    ("length(name) * length(city) - 2", "10"),
    ("2 * (length(name & city) + 1)", "16"),
    ('upper(lower(name) & "x") & "y"', "ANNXy"),
    ("length(length(name & city & name))", "2"),
    ("upper(((name)))", "ANN"),
    ("length(name) -2", "1"),
    ('upper("a") & n + 1 & "b"', "A5b"),
    ("length(" * 2000 + "name" + ")" * 2000, "1"),
]


@pytest.mark.parametrize("calculation, expected", TEXTS)
def test_texts(calculation, expected):
    assert result(calculation) == expected


@pytest.mark.parametrize(
    "calculation",
    [
        'gone & "a"',
        'name & ""',
        "gone & gone",
        '"a" & gone',
        "upper(gone)",
        "lower(gone)",
        "length(gone)",
        'length("")',
    ],
)
def test_missing_stays_missing(calculation):
    assert result(calculation) == ""


@pytest.mark.parametrize(
    "calculation, complaint",
    [
        ("(1 & 2) + 1", "not a number: 12"),
        ("upper(1) + 1", "not a number: 1"),
        ("lower(2) * 1", "not a number: 2"),
        ("1 & name + 1", "not a number: Ann"),
        ("length(name + 1)", "not a number: Ann"),
        ("upper(missing_one)", "unknown column missing_one"),
        ("a & upper(b)", "unknown column a"),
    ],
)
def test_text_errors(calculation, complaint):
    out = run(f"{TABLE}from t | let x = {calculation}\n")
    assert out == (f"error line 5: {complaint}\n\n", 1)


BAD_STAGES = [
    "let x = upper()",
    "let x = upper(name",
    "let x = upper name",
    "let x = upper(name, city)",
    "let x = Upper(name)",
    "let x = size(name)",
    "let x = name &",
    "let x = & name",
    "let x = name && city",
    "let x = - length(name)",
    "where upper(name = city)",
    "sort upper(name)",
    "select length(name)",
]


@pytest.mark.parametrize("stage", BAD_STAGES)
def test_bad_texts(stage):
    out = run(f"{TABLE}from t | {stage}\n")
    assert out == ("error line 5: bad query\n\n", 1)


CONDITIONS = [
    'name & city = "AnnRome"',
    '(name) & city = "AnnRome"',
    '(name & city) = "AnnRome"',
    '(name & city = "AnnRome")',
    'upper(name) = "ANN"',
    '(upper(name)) = "ANN"',
    '(upper(name) = "ANN" or n = 0) and length(city) = 4',
    'not upper(name) = "Ann"',
    "length(name) < n",
    "n & 1 = 4 & 1",
    "1 & 2 != 12",
    "upper(gone) is missing",
    "name & city is not missing",
]


@pytest.mark.parametrize("condition", CONDITIONS)
def test_texts_in_conditions(condition):
    out, code = run(f"{TABLE}from t | where {condition} | select name\n")
    assert (out, code) == ("name\nAnn\n\n", 0)


@pytest.mark.parametrize("word", ["upper", "lower", "length"])
def test_function_names_can_name_columns(word):
    table = f"table t\n{word}\nab\nend\n"
    query = f"from t | where not {word}({word}) is missing"
    query += f" | let x = {word} & {word}({word}) | select {word}\n"
    assert run(table + query) == (f"{word}\nab\n\n", 0)


@pytest.mark.parametrize("word", ["not", "and", "or"])
def test_words_of_conditions_before_the_join_sign(word):
    table = f"table t\n{word}\na\nend\n"
    query = f'from t | where {word} & "b" = "ab"\n'
    assert run(table + query) == (f"{word}\na\n\n", 0)
