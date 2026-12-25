import pytest

from test_main import run

CITIES = """table people
name, age, city
Ann, 31, Rome
Cy, , Oslo

Bo, 25,
, ,
end
"""

ANN, CY, BO, NOBODY = "Ann,31,Rome", "Cy,,Oslo", "Bo,25,", ",,"


def check(condition, rows):
    printed = "".join(f"{row}\n" for row in ["name,age,city", *rows])
    out = run(CITIES + f"from people | where {condition}\n")
    assert out == (printed + "\n", 0)


def test_missing_values_print_as_nothing():
    out = run(CITIES + "from people\n")
    assert out == (f"name,age,city\n{ANN}\n{CY}\n{BO}\n{NOBODY}\n\n", 0)


def test_one_missing_column_prints_empty_lines():
    out = run(CITIES + "from people | select age\n")
    assert out == ("age\n31\n\n25\n\n\n", 0)


@pytest.mark.parametrize("sign", ["=", "!=", "<", "<=", ">", ">="])
@pytest.mark.parametrize(
    "left, right",
    [("age", '""'), ('""', "age"), ('""', '""'), ('""', "1"), ('"a"', '""')],
)
def test_comparisons_with_a_missing_constant_are_false(left, sign, right):
    check(f"{left} {sign} {right}", [])


@pytest.mark.parametrize(
    "condition, rows",
    [
        ("age != 31", [BO]),
        ("age < 100", [ANN, BO]),
        ('age < "z"', [ANN, BO]),
        ('city != "Rome"', [CY]),
        ("city > 0", [ANN, CY]),
        ("name = city", []),
        ("name != age", [ANN, BO]),
    ],
)
def test_comparisons_with_a_missing_cell_are_false(condition, rows):
    check(condition, rows)


@pytest.mark.parametrize(
    "condition, rows",
    [
        ("age is missing", [CY, NOBODY]),
        ("age is not missing", [ANN, BO]),
        ("CITY is missing", [BO, NOBODY]),
        ('"" is missing', [ANN, CY, BO, NOBODY]),
        ('"" is not missing', []),
        ('" " is missing', []),
        ("0 is missing", []),
        ('"a" is not missing', [ANN, CY, BO, NOBODY]),
    ],
)
def test_is_missing(condition, rows):
    check(condition, rows)


def test_words_of_the_test_may_be_column_names():
    text = "table t\nis,not,missing\n,1,2\nend\n"
    queries = (
        "from t | where is is missing\n"
        "from t | where not is not missing\n"
        "from t | where missing is missing\n"
    )
    row = "is,not,missing\n,1,2\n\n"
    assert run(text + queries) == (row + row + "is,not,missing\n\n", 0)


@pytest.mark.parametrize(
    "stage",
    [
        "where is missing",
        "where age is",
        "where age is not",
        "where age missing",
        "where age not missing",
        "where age is empty",
        "where age is not not missing",
        "where age not is missing",
        "where age IS missing",
        "where age is Missing",
        "where age is missing 1",
        "where age = missing is missing",
        'where age is ""',
        'where age = """',
        'select ""',
    ],
)
def test_bad_missing_test(stage):
    out = run(CITIES + f"from people | {stage}\n")
    assert out == ("error line 9: bad query\n\n", 1)


def test_unknown_column():
    out = run(CITIES + "from people | where agee is missing\n")
    assert out == ("error line 9: unknown column agee\n\n", 1)
