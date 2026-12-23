"""Empty cells and `""` are missing values."""
import pytest

from test_main import run

TOWNS = "table towns\nname, age, city\nAnn, 31, Rome\nCy, , Oslo\n\n, 25,\nend\n"
HEADER = "name,age,city"
ANN, CY, NAMELESS = "Ann,31,Rome", "Cy,,Oslo", ",25,"
EVERY_ROW = [ANN, CY, NAMELESS]


def assert_kept(condition, rows):
    text = TOWNS + f"from towns | where {condition}\n"
    assert run(text) == (0, "\n".join([HEADER, *rows]) + "\n\n")


def test_missing_values_print_as_nothing():
    text = TOWNS + "from towns\n"
    assert run(text) == (0, "\n".join([HEADER, *EVERY_ROW]) + "\n\n")


def test_empty_cells_at_every_place():
    text = "table t\na,b,c\n,,\nend\nfrom t\nfrom t | where c is missing\n"
    assert run(text) == (0, "a,b,c\n,,\n\n" * 2)


@pytest.mark.parametrize("sign", ["=", "!=", "<", "<=", ">", ">="])
@pytest.mark.parametrize(
    "left, right",
    [("age", '""'), ('""', "age"), ('""', '""'), ("age", "city")],
)
def test_comparison_with_missing_is_false(sign, left, right):
    text = "table t\nage, city\n, Oslo\n3,\n,\nend\n"
    query = f"from t | where {left} {sign} {right}\n"
    assert run(text + query) == (0, "age,city\n\n")


@pytest.mark.parametrize(
    "condition, rows",
    [
        ("age != 31", [NAMELESS]),
        ("age < 99", [ANN, NAMELESS]),
        ('city < "z"', [ANN, CY]),
        ("age is missing", [CY]),
        ("age is not missing", [ANN, NAMELESS]),
        ("AGE is missing", [CY]),
        ('"" is missing', EVERY_ROW),
        ('"" is not missing', []),
        ('" " is missing', []),
        ("0 is missing", []),
        ('"x" is not missing', EVERY_ROW),
        ("age is missing | where city is not missing", [CY]),
    ],
)
def test_conditions(condition, rows):
    assert_kept(condition, rows)


def test_words_of_the_test_are_still_names():
    text = "table t\nis, not, missing\n, 1, 1\nend\n"
    query = "from t | where is is missing | where not = missing\n"
    assert run(text + query) == (0, "is,not,missing\n,1,1\n\n")


@pytest.mark.parametrize(
    "condition",
    [
        "age is",
        "age is not",
        "age missing",
        "age not missing",
        "age is empty",
        "age is missing 1",
        "age is not not missing",
        "age IS missing",
        "age is MISSING",
        "age = missing is",
        "is missing",
    ],
)
def test_bad_missing_test(condition):
    text = TOWNS + f"from towns | where {condition}\n"
    assert run(text) == (1, "error line 8: bad query\n\n")


def test_unknown_column_in_missing_test():
    text = TOWNS + "from towns | where x is missing\n"
    assert run(text) == (1, "error line 8: unknown column x\n\n")
