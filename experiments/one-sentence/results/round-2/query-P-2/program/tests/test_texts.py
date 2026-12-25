import pytest

from test_let import failed, printed, table
from test_main import run

PERSON = table("name, city, n, price, m", "Ann, Rome, 6, 3.50,")


def calculated(calculation):
    out, code = run(f"{PERSON}from t | let x = {calculation} | select x\n")
    assert code == 0, out
    return out.split("\n")[1]


@pytest.mark.parametrize(
    "written, shown",
    [
        ('name & " from " & city', "Ann from Rome"),
        ("name&city", "AnnRome"),
        ('"No. " & n + 1', "No. 7"),
        ('n - 1 & "x" & n * 2', "5x12"),
        ("n & -1", "6-1"),
        ('price & "x"', "3.5x"),
        ("1 / 3 & 2 / 3", "0.330.67"),
        ('-0.001 & "x"', "0x"),
        ('"1.50" & "x"', "1.50x"),
        ("1 & 2", "12"),
        ('"a," & "b"', '"a,b"'),
        ('" " & name', '" Ann"'),
        ("upper(name & city)", "ANNROME"),
        ("lower (name)", "ann"),
        ('upper("straße")', "STRASSE"),
        ('length(upper("ß"))', "2"),
        ('lower("ÄB")', "äb"),
        ("length(price)", "3"),
        ("length(1 / 3)", "4"),
        ('length("""")', "1"),
        ("length(name) + length(city) * 2", "11"),
        ("upper(lower(name)) & length((city))", "ANN4"),
        ("(upper(name)) & (n)", "ANN6"),
        ("n -length(name)", "3"),
        ("length(12) -1", "1"),
        ('m & "x"', ""),
        ('"x" & m', ""),
        ('name & ""', ""),
        ("upper(m)", ""),
        ("lower(m)", ""),
        ("length(m)", ""),
        ('length("")', ""),
    ],
)
def test_calculations(written, shown):
    assert calculated(written) == shown


@pytest.mark.parametrize(
    "calculation, text",
    [
        ("(1 & 2) + 1", "12"),
        ("upper(n) * 2", "6"),
        ("lower(n) - 1", "6"),
        ('1 + (price & "x")', "3.5x"),
    ],
)
def test_texts_are_not_numbers(calculation, text):
    out = run(f"{PERSON}from t | let x = {calculation}\n")
    assert out == failed(f"not a number: {text}", PERSON)


def test_a_made_text_is_compared_and_summed_as_text():
    query = "from t | let x = 1 & 2 | where x = 12\n"
    assert run(PERSON + query) == printed("name,city,n,price,m,x")
    query = "from t | let x = 1 & 2 | group name: sum(x) as s\n"
    assert run(PERSON + query) == failed("not a number: 12", PERSON)


@pytest.mark.parametrize(
    "holding",
    [
        'name & city = "AnnRome"',
        '(name) & city = "AnnRome"',
        '(name & city) = "AnnRome"',
        '(upper(name) = "ANN")',
        'not upper(name) = "Ann"',
        "length(name) > 2 and (length(city)) = 4",
        "(n & m) is missing",
        'n & "x" > 1000',
    ],
)
def test_conditions(holding):
    query = f"from t | where {holding} | select name\n"
    assert run(PERSON + query) == printed("name", "Ann")


@pytest.mark.parametrize("name", ["upper", "lower", "length"])
def test_function_names_are_still_column_names(name):
    text = table(f"{name}, not", "ab, c")
    query = f"from t | let x = {name}({name}) & {name} | where not & {name} != 1\n"
    out, code = run(text + query)
    assert code == 0, out
    query = f"from t | where ({name}) is not missing | select {name}\n"
    assert run(text + query) == printed(name, "ab")


def test_unknown_columns_are_reported_from_the_left():
    out = run(f"{PERSON}from t | let x = upper(y) & z\n")
    assert out == failed("unknown column y", PERSON)


@pytest.mark.parametrize(
    "calculation",
    [
        "a &",
        "n&-n",
        "& a",
        "a && b",
        "upper()",
        "upper(a",
        "upper a",
        "upper(a, b)",
        "size(a)",
        "Upper(a)",
        "-length(a)",
    ],
)
def test_bad_query(calculation):
    out = run(f"{PERSON}from t | let x = {calculation}\n")
    assert out == failed("bad query", PERSON)


def test_very_long_and_deep_calculations():
    assert calculated("length(" + "1 & " * 5000 + "1)") == "5001"
    assert calculated("upper(" * 3000 + "name" + ")" * 3000) == "ANN"
