"""`and`, `or` and `not` in `where`."""

import pytest

from test_main import run as run_program

PEOPLE = """table people
name, age, city
Ann, 31, Oslo
Bo, 45, Rome
Cy, 50,
Di, , Rome
Ed, 20, Oslo
end
"""


def ask_people(query):
    return run_program(PEOPLE + query + "\n")


def failure(message):
    return f"error line 9: {message}\n\n", 1


def names(*expected):
    return "".join(f"{line}\n" for line in ("name", *expected)) + "\n", 0


@pytest.mark.parametrize(
    "condition, expected",
    [
        ('age > 30 and not (city = "Oslo" or city is missing)', ["Bo"]),
        ('age > 30 and city = "Oslo"', ["Ann"]),
        ('age < 30 or city = "Rome"', ["Bo", "Di", "Ed"]),
        ("not age > 30", ["Di", "Ed"]),
        ("not not age > 30", ["Ann", "Bo", "Cy"]),
        ("not age is missing", ["Ann", "Bo", "Cy", "Ed"]),
        ("not age is not missing", ["Di"]),
        # `not` before `and` before `or`.
        ('not age = 31 and city = "Oslo"', ["Ed"]),
        ('not (age = 31 and city = "Oslo")', ["Bo", "Cy", "Di", "Ed"]),
        ('age = 20 or age = 31 and city = "Rome"', ["Ed"]),
        ('age = 31 and city = "Rome" or age = 20', ["Ed"]),
        ('(age = 20 or age = 31) and city = "Oslo"', ["Ann", "Ed"]),
        ("age = 20 or age = 31 or age = 45", ["Ann", "Bo", "Ed"]),
        ("age > 20 and age > 31 and age > 45", ["Cy"]),
        # Parentheses of calculations and of conditions together.
        ("(age + 1) * 2 > 90", ["Bo", "Cy"]),
        ("((age) -1 = 30)", ["Ann"]),
        ("age -1 = 30 or (age -5 = 40)", ["Ann", "Bo"]),
        ("not ((age + (1)) > 32 or (age) is missing)", ["Ann", "Ed"]),
        ('name = "(" or (name = "=")', []),
    ],
)
def test_conditions(condition, expected):
    assert ask_people(f"from people | where {condition} | select name") == names(*expected)


@pytest.mark.parametrize(
    "condition",
    [
        "age > 100 and name + 1 = 1",
        "age > 100 and name + 1 = 1",
        "not (age < 100 or age is missing or name + 1 = 1)",
        "age > 100 and (name + 1 = 1 or name + 1 = 1) and name + 1 = 1",
    ],
)
def test_decided_right_side_is_not_worked_out(condition):
    assert ask_people(f"from people | where {condition} | select name") == names()


@pytest.mark.parametrize(
    "condition, message",
    [
        ("name + 1 = 1 or 1 = 1", "not a number: Ann"),
        ("1 = 1 and name + 1 = 1", "not a number: Ann"),
        ("1 = 2 or name + 1 = 1", "not a number: Ann"),
        # Only the row without an age gets to the right side.
        ("age > 0 or name + 1 = 1", "not a number: Di"),
        ("1 = 2 and x = 1", "unknown column x"),
        ("1 = 1 or not (y is missing)", "unknown column y"),
        ("name + 1 = 1 and x = 1", "unknown column x"),
    ],
)
def test_errors(condition, message):
    assert ask_people(f"from people | where {condition}") == failure(message)


@pytest.mark.parametrize(
    "bad_stage",
    [
        "where not",
        "where and age = 1",
        "where age = 1 and",
        "where age = 1 or or age = 2",
        "where age = 1 not age = 2",
        "where age and age = 1",
        "where (age) and age = 1",
        "where (age = 1",
        "where (age = 1) )",
        "where (age = 1) + 1 = 2",
        "where (age = 1) = 1",
        "where (age = 1) is missing",
        "where age + (age = 1) = 1",
        "where ()",
        "where age is not not missing",
        "let x = age = 1",
        "let and = 1",
        "let or = 1",
    ],
)
def test_bad_condition(bad_stage):
    assert ask_people(f"from people | {bad_stage}") == failure("bad query")


@pytest.mark.parametrize(
    "long_condition",
    [
        "(" * 3000 + "age = 31" + ")" * 3000,
        "not " * 3000 + "age = 31",
        "age = 31" + " and age = 31" * 3000,
        "age = 0 or " * 3000 + "age = 31",
        "(age = 0 or " * 3000 + "age = 31" + ")" * 3000,
    ],
)
def test_no_limit_on_length_or_depth(long_condition):
    query = f"from people | where {long_condition} | select name"
    assert ask_people(query) == names("Ann")
