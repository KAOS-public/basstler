"""`and`, `or` and `not` in `where`."""

import itertools
import random

import pytest

from test_main import run

PEOPLE = """table people
name, age, city
Ann, 31, Rome
Cy, 40, Oslo
Bo, 25, Oslo
Di, 50,
Ed, , Rome
end
"""


def check(condition, names, table=PEOPLE):
    """Checks which names pass the condition."""
    out, code = run(table + f"from people | where {condition} | select name\n")
    printed = "".join(f"{name}\n" for name in names)
    assert (out, code) == (f"name\n{printed}\n", 0)


@pytest.mark.parametrize(
    "condition, names",
    [
        ('age > 30 and not (city = "Oslo" or city is missing)', ["Ann"]),
        ('age > 30 and city = "Oslo"', ["Cy"]),
        ('age < 30 or city = "Rome"', ["Ann", "Bo", "Ed"]),
        ("not age > 30", ["Bo", "Ed"]),
        ("not not age > 30", ["Ann", "Cy", "Di"]),
        ('not age > 30 and city = "Rome"', ["Ed"]),
        ('not (age > 30 and city = "Rome")', ["Cy", "Bo", "Di", "Ed"]),
        ('age = 25 or age > 30 and city = "Rome"', ["Ann", "Bo"]),
        ('(age = 25 or age > 30) and city = "Rome"', ["Ann"]),
        ("not city is missing and age is not missing", ["Ann", "Cy", "Bo"]),
        ("((age)) > 30 and (((city is missing)))", ["Di"]),
        ("(age + 1) * 2 > 80", ["Cy", "Di"]),
        ("((age + 1) * 2 > 80)", ["Cy", "Di"]),
        ("(((age) + 1) * (2) > (80) or (age) is missing)", ["Cy", "Di", "Ed"]),
        ("(age - 1 is missing)", ["Ed"]),
        ("not(age>30)and(city is missing)or(age=25)", ["Bo"]),
    ],
)
def test_conditions(condition, names):
    check(condition, names)


@pytest.mark.parametrize(
    "condition",
    [
        "age > 0 or age is missing or name + 1 > 0",
        'not (age < 0 and name + 1 > 0) or name + 1 = 1',
        "0 = 1 and name + 1 = 1 and name + 1 = 1 or 1 = 1",
        "1 = 1 or (name + 1 = 1 and name + 1 = 1) or name + 1 = 1",
        "not (0 = 1 and (name + 1 = 1 or name + 1 = 1))",
    ],
)
def test_decided_right_side_is_not_worked_out(condition):
    check(condition, ["Ann", "Cy", "Bo", "Di", "Ed"])


def test_right_side_is_skipped_row_by_row():
    table = "table people\nname,v\nAnn,1\nBo,x\nCy,2\nend\n"
    check('name != "Bo" and v + 1 > 0', ["Ann", "Cy"], table)


@pytest.mark.parametrize(
    "condition, message",
    [
        ("1 = 1 and name + 1 = 1", "not a number: Ann"),
        ("1 = 0 or name + 1 = 1", "not a number: Ann"),
        ("name + 1 = 1 and 1 = 0", "not a number: Ann"),
        ("1 = 0 and x = 1", "unknown column x"),
        ("1 = 1 or x is missing", "unknown column x"),
        ("not (x = 1 and y = 1)", "unknown column x"),
    ],
)
def test_errors(condition, message):
    out = run(PEOPLE + f"from people | where {condition}\n")
    assert out == (f"error line 9: {message}\n\n", 1)


@pytest.mark.parametrize(
    "condition",
    [
        "age > 1 and",
        "or age > 1",
        "not",
        "not ()",
        "()",
        "(age > 1",
        "age > 1)",
        "(age) and age > 1",
        "age and age > 1",
        "(age > 1) = 1",
        "(age > 1) + 1 = 1",
        "1 + (age > 1)",
        "(1 + (age > 1))",
        "age > (1 or age < 2)",
        "age > (1",
        "(age + (1) > 1",
        "((age) + (1 > 1))",
        "(age > 1) is missing",
        "age > 1 age > 1",
        "age > 1 AND age > 1",
        "age > 1 and or age > 1",
    ],
)
def test_bad_condition(condition):
    out = run(PEOPLE + f"from people | where {condition}\n")
    assert out == ("error line 9: bad query\n\n", 1)


@pytest.mark.parametrize(
    "condition",
    [
        "and = 1 and or = 2",
        "not = 3",
        "not not = 4",
        "not + 1 = 4",
        "not - 1 = 2",
        "not is not missing",
        "not not is missing",
        "not is = 9",
        "not is is missing",
        "(not) = 3 and (not is not missing)",
        "((not) + 1 = 4)",
        "not (not) = 4",
    ],
)
def test_words_as_column_names(condition):
    table = "table people\nname,and,or,not,is\nA,1,2,3,4\nend\n"
    check(condition, ["A"], table)


def test_long_and_deep_conditions():
    count = 20000
    check("not " * count + "age = 31", ["Ann"])
    check("(" * count + "age = 31" + ")" * count, ["Ann"])
    check("(age = 31 or " * count + "age = 25" + ")" * count, ["Ann", "Bo"])
    check(" and ".join(["age = 31"] * count), ["Ann"])
    check(" or ".join(["age = 31"] * count), ["Ann"])
    check("not (" * count + "age = 31" + ")" * count, ["Ann"])


def random_condition(depth):
    """Returns a condition on the columns a, b, c, also valid in Python."""
    if depth == 0 or random.random() < 0.3:
        return f"({random.choice('abc')}) == 1"
    kind = random.choice(["and", "or", "not", "()"])
    if kind == "not":
        return f"not {random_condition(depth - 1)}"
    if kind == "()":
        return f"({random_condition(depth - 1)})"
    return f"{random_condition(depth - 1)} {kind} {random_condition(depth - 1)}"


def test_agrees_with_python():
    random.seed(14)
    rows = list(itertools.product((0, 1), repeat=3))
    table = "table t\na,b,c\n" + "".join(f"{a},{b},{c}\n" for a, b, c in rows)
    conditions = [random_condition(6) for _ in range(300)]
    queries = "".join(
        f"from t | where {condition.replace('==', '=')}\n" for condition in conditions
    )
    expected = "".join(
        "a,b,c\n"
        + "".join(
            f"{a},{b},{c}\n"
            for a, b, c in rows
            if eval(condition, {}, {"a": a, "b": b, "c": c})
        )
        + "\n"
        for condition in conditions
    )
    assert run(table + "end\n" + queries) == (expected, 0)
