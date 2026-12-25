import itertools

import pytest
from test_let import failed
from test_main import run

PEOPLE = (
    "table people\nname, age, city\n"
    "Ann, 41, Rome\nBo, 35, Oslo\nCy, 50,\nDi, 20, Rome\nEd, , Rome\nend\n"
)


def names(condition):
    out, code = run(f"{PEOPLE}from people | where {condition} | select name\n")
    assert code == 0, out
    return out.split("\n")[1:-2]


def test_the_requirement_example():
    condition = 'age > 30 and not (city = "Oslo" or city is missing)'
    assert names(condition) == ["Ann"]


# How the parts bind, and where parentheses may stand.
@pytest.mark.parametrize(
    "condition, expected",
    [
        ("not age > 30", "Di Ed"),
        ("not not age > 30", "Ann Bo Cy"),
        ("not age is missing", "Ann Bo Cy Di"),
        ("not age is not missing", "Ed"),
        ('age > 30 and city = "Rome"', "Ann"),
        ('age > 40 or city = "Oslo"', "Ann Bo Cy"),
        ('not age > 30 and city = "Rome"', "Di Ed"),
        ('not (age > 30 and city = "Rome")', "Bo Cy Di Ed"),
        ('age < 30 or age > 40 and city = "Rome"', "Ann Di"),
        ('(age < 30 or age > 40) and city = "Rome"', "Ann Di"),
        ('age > 40 and city = "Rome" or age < 30', "Ann Di"),
        ('age > 40 and (city = "Rome" or age < 30)', "Ann"),
        ("((age > 40))", "Ann Cy"),
        ("(age) > 40", "Ann Cy"),
        ("((age) > 40)", "Ann Cy"),
        ("((age + 1) * 2 > 80 and (age) is not missing)", "Ann Cy"),
        ("(age) -1 = 40", "Ann"),
        ("(age) - 1 = 40", "Ann"),
        ("((age)) is missing", "Ed"),
        ("not(age>40)or(age<30)", "Bo Di Ed"),
        ("not (age) > 40", "Bo Di Ed"),
    ],
)
def test_conditions(condition, expected):
    assert names(condition) == expected.split()


# Python binds these words in the same way.
@pytest.mark.parametrize(
    "condition",
    [
        "a = 1 or b = 1 and c = 1",
        "a = 1 and b = 1 or c = 1",
        "not a = 1 or not b = 1 and not c = 1",
        "not (a = 1 or b = 1) and c = 1",
        "a = 1 and not (b = 1 and not (c = 1 or a = 1))",
        "(a = 1 or b = 1) and (b = 1 or c = 1)",
        "a = 1 or (b = 1 or (c = 1 and a = 1)) or b = 1",
    ],
)
def test_all_outcomes(condition):
    rows = list(itertools.product([0, 1], repeat=3))
    text = "table t\na, b, c\n" + "".join(f"{a},{b},{c}\n" for a, b, c in rows)
    out, code = run(f"{text}end\nfrom t | where {condition}\n")
    python = condition.replace(" = ", " == ")
    expected = [
        f"{a},{b},{c}" for a, b, c in rows if eval(python, {}, {"a": a, "b": b, "c": c})
    ]
    assert (out.split("\n")[1:-2], code) == (expected, 0)


# Each of these would fail on the right.
@pytest.mark.parametrize(
    "condition",
    [
        "a = 1 or t + 1 = 1",
        "a = 2 and t + 1 = 1",
        "not (a = 1 or t + 1 = 1)",
        "(a = 2 and t + 1 = 1) or a = 1",
        "a = 1 or a = 2 and t + 1 = 1",
        "a = 2 and (t = 1 or t + 1 = 1)",
    ],
)
def test_the_right_side_is_not_worked_out_if_decided(condition):
    out, code = run(f"table t\na, t\n1, x\nend\nfrom t | where {condition}\n")
    assert code == 0, out


@pytest.mark.parametrize(
    "condition, message",
    [
        ("a = 1 and t + 1 = 1", "not a number: x"),
        ("a = 2 or t + 1 = 1", "not a number: x"),
        ("t + 1 = 1 or a = 1", "not a number: x"),
        ("a = 1 or y = 1", "unknown column y"),
        ("a = 2 and y is missing", "unknown column y"),
        ("not (y = 1 or z = 1)", "unknown column y"),
        ("t + 1 = 1 or y = 1", "unknown column y"),
    ],
)
def test_errors(condition, message):
    text = "table t\na, t\n1, x\nend\n"
    assert run(f"{text}from t | where {condition}\n") == failed(message, text)


# Conditions and values cannot take each other's place.
@pytest.mark.parametrize(
    "condition",
    [
        "not",
        "not not",
        "a = 1 and",
        "or a = 1",
        "a = 1 or or a = 1",
        "a = 1 not a = 1",
        "a = 1 AND a = 1",
        "NOT a = 1",
        "(a = 1",
        "a = 1)",
        "()",
        "(a)",
        "a and a = 1",
        "(a = 1) = 1",
        "(a = 1) is missing",
        "(a = 1) + 1 = 2",
        "a = (a = 1)",
        "(a = 1) (a = 1)",
        "((a = 1) and (a = 1)",
        "a + (a = 1) = 2",
        "a = 1 | where a = 1)",
        "(a = 1 | where a = 1)",
    ],
)
def test_bad_query(condition):
    text = "table t\na\n1\nend\n"
    assert run(f"{text}from t | where {condition}\n") == failed("bad query", text)


# A column may be named like one of the new words.
@pytest.mark.parametrize(
    "condition",
    [
        "not = 1",
        "not != 2",
        "not + 1 = 2",
        "not - 1 = 0",
        "not * 2 >= not",
        "(not) = 1",
        "(not = 1)",
        "not is not missing",
        "not not is missing",
        "not not = 2",
        "and = 2 and or = 3",
        "not or = 4 and (and = 2 or or = 0)",
        "not is = 9",
        "not is is missing",
        "not is + 1 = 9",
        "is is not missing and not is is missing",
    ],
)
def test_the_new_words_are_still_names(condition):
    text = "table t\nnot, and, or, is\n1, 2, 3, 4\nend\n"
    out = "not,and,or,is\n1,2,3,4\n\n"
    assert run(f"{text}from t | where {condition}\n") == (out, 0)


# Far beyond what recursion could handle.
@pytest.mark.parametrize(
    "condition",
    [
        "(" * 5000 + "a = 1" + ")" * 5000,
        "not " * 5000 + "a = 1",
        "a = 1" + " and a = 1" * 5000,
        "a = 2" + " or a = 2" * 5000 + " or a = 1",
        "a = 1 and (" * 3000 + "a = 1" + ")" * 3000,
        "(" * 3000 + "a = 1" + " or a = 2)" * 3000,
    ],
    ids=["parentheses", "not", "and", "or", "nested_and", "nested_or"],
)
def test_long_and_deep_conditions(condition):
    out, code = run(f"table t\na\n1\nend\nfrom t | where {condition}\n")
    assert (out, code) == ("a\n1\n\n", 0)
