import pytest

from test_main import run

PEOPLE = "table people\nname, age, city\nAnn, 31, Rome\nCy, , Oslo\n, 25,\nend\n"
HEADER = "name,age,city"
ANN = "Ann,31,Rome"
CY = "Cy,,Oslo"
NAMELESS = ",25,"


def answer(query):
    return run(f"{PEOPLE}{query}\n")


def printed(*rows):
    return "".join(f"{line}\n" for line in [HEADER, *rows]) + "\n", 0


def test_example():
    assert answer("from people | where age is not missing") == printed(ANN, NAMELESS)


def test_missing_values_print_as_nothing():
    assert answer("from people") == printed(ANN, CY, NAMELESS)


def test_empty_cells_at_every_place():
    text = "table t\na, b, c\n,,\n , \t,\nend\nfrom t\n"
    assert run(text) == ("a,b,c\n,,\n,,\n\n", 0)


def test_blank_lines_are_skipped_and_missing_rows_of_one_column_are_not():
    text = "table t\na\n\n1\n  \nend\nfrom t\nfrom t | where a is missing\n"
    assert run(text) == ("a\n1\n\na\n\n", 0)


@pytest.mark.parametrize("sign", ["=", "!=", "<", "<=", ">", ">="])
@pytest.mark.parametrize(
    "left, right",
    [
        ("age", "1"),
        ("1", "age"),
        ("age", '"a"'),
        ('"a"', "age"),
        ("age", "age"),
        ("age", '""'),
        ('""', '""'),
        ('""', "1"),
    ],
)
def test_comparison_with_a_missing_value_is_false(sign, left, right):
    table = "table t\nage, x\n, 1\nend\n"
    query = f"from t | where {left} {sign} {right}\n"
    assert run(table + query) == ("age,x\n\n", 0)


@pytest.mark.parametrize(
    "condition, rows",
    [
        ("age is missing", [CY]),
        ("AGE is not missing", [ANN, NAMELESS]),
        ("name is missing", [NAMELESS]),
        ("city is missing", [NAMELESS]),
        ('"" is missing', [ANN, CY, NAMELESS]),
        ('"" is not missing', []),
        ('" " is missing', []),
        ("0 is missing", []),
        ('"a" is not missing', [ANN, CY, NAMELESS]),
        ("age != 31", [NAMELESS]),
        ('name != ""', []),
    ],
)
def test_conditions(condition, rows):
    assert answer(f"from people | where {condition}") == printed(*rows)


def test_new_words_are_still_names():
    text = "table t\nis, not, missing\n, 1, 2\nend\n"
    query = "from t | where is is missing | where missing is not missing\n"
    assert run(text + query) == ("is,not,missing\n,1,2\n\n", 0)


@pytest.mark.parametrize(
    "condition",
    [
        "is missing",
        "age is",
        "age is not",
        "age not missing",
        "age missing",
        "age is 1",
        "age IS missing",
        "age is Missing",
        "age is not not missing",
        "age is missing 1",
        "age = missing is",
        'age is ""',
        'age = """',
    ],
)
def test_bad_condition(condition):
    result = answer(f"from people | where {condition}")
    assert result == ("error line 7: bad query\n\n", 1)


def test_unknown_column():
    result = answer("from people | where x is missing")
    assert result == ("error line 7: unknown column x\n\n", 1)
