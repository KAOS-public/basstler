"""`and`, `or`, `not` and parentheses in `where`."""
from itertools import product

import pytest

from test_main import run

BITS = list(product([0, 1], repeat=3))


def assert_kept_where(condition, truth):
    """Compare with Python's own reading over every combination of a, b, c."""
    rows = [f"{a},{b},{c}" for a, b, c in BITS]
    text = "\n".join(["table t", "a,b,c", *rows, "end", ""])
    kept = [row for row, bits in zip(rows, BITS) if truth(*bits)]
    expected = "\n".join(["a,b,c", *kept]) + "\n\n"
    assert run(text + f"from t | where {condition}\n") == (0, expected)


LOGIC = [
    ("a = 1 and b = 1", lambda a, b, c: a and b),
    ("a = 1 or b = 1", lambda a, b, c: a or b),
    ("not a = 1", lambda a, b, c: not a),
    ("not a = 1 and b = 1", lambda a, b, c: not a and b),
    ("not a = 1 or b = 1", lambda a, b, c: not a or b),
    ("not not a = 1", lambda a, b, c: a),
    ("a = 1 or b = 1 and c = 1", lambda a, b, c: a or b and c),
    ("a = 1 and b = 1 or c = 1", lambda a, b, c: a and b or c),
    ("(a = 1 or b = 1) and c = 1", lambda a, b, c: (a or b) and c),
    ("not (a = 1 or b = 1)", lambda a, b, c: not (a or b)),
    ("not (not a = 1 and (b = 1 or not c = 1))",
     lambda a, b, c: not (not a and (b or not c))),
    ("a = 1 and b = 1 and c = 1", lambda a, b, c: a and b and c),
    ("a = 1 or b = 1 or c = 1", lambda a, b, c: a or b or c),
    ("((a = 1))", lambda a, b, c: a),
    ("(a) = 1", lambda a, b, c: a),
    ("(a + b) * 2 > 2", lambda a, b, c: (a + b) * 2 > 2),
    ("((a + b) * c = 2 or (c) is missing)", lambda a, b, c: (a + b) * c == 2),
    ("(((a) + 1) -1 = 1) and b = 1", lambda a, b, c: a and b),
    ("not(a)=1", lambda a, b, c: not a),
    ("not -1 = a", lambda a, b, c: True),
]


@pytest.mark.parametrize("condition, truth", LOGIC)
def test_logic(condition, truth):
    assert_kept_where(condition, truth)


PEOPLE = "table p\nage, city\n31, Rome\n40, Oslo\n50,\n, Rome\nend\n"


MISSING_CASES = [
    ('age > 30 and not (city = "Oslo" or city is missing)', ["31,Rome"]),
    ("not age > 30", [",Rome"]),
    ('not city != "Rome"', ["31,Rome", "50,", ",Rome"]),
    ("not age is missing and not city is not missing", ["50,"]),
]


@pytest.mark.parametrize("condition, rows", MISSING_CASES)
def test_missing_values(condition, rows):
    expected = "\n".join(["age,city", *rows]) + "\n\n"
    assert run(PEOPLE + f"from p | where {condition}\n") == (0, expected)


def assert_result(condition, code, output):
    text = "table t\nv, w\n0, x\nend\n" + f"from t | where {condition}\n"
    assert run(text) == (code, output)


DECIDED = [
    "v = 1 and w + 1 = 1",
    "v = 0 or w + 1 = 1",
    "v = 1 and (w + 1 = 1 or w * 1 = 1)",
    "v = 1 and w + 1 = 1 and w * 1 = 1",
    "v = 0 or w + 1 = 1 or w * 1 = 1",
]


@pytest.mark.parametrize("condition", DECIDED)
def test_decided_right_side_is_not_worked_out(condition):
    kept = "0,x\n" if condition.startswith("v = 0") else ""
    assert_result(condition, 0, f"v,w\n{kept}\n")


ERRORS = [
    ("v = 0 and w + 1 = 1", "not a number: x"),
    ("v = 1 or w + 1 = 1", "not a number: x"),
    ("v = 1 and v = 1 or w + 1 = 1", "not a number: x"),
    ("v = 1 and y = 1", "unknown column y"),
    ("v = 0 or y is missing", "unknown column y"),
    ("not (x = 1 or y = 1)", "unknown column x"),
]


@pytest.mark.parametrize("condition, message", ERRORS)
def test_errors(condition, message):
    assert_result(condition, 1, f"error line 5: {message}\n\n")


BAD = [
    "not", "v = 1 and", "or v = 1", "v and w = 1", "(v = 1", "v = 1)",
    "((v) = 1", "(v)) = 1", "()", "(v = 1) = 1", "(v = 1) + 1 = 1",
    "v = (w = 1)", "v + (not w = 1) = 1", "(v = 1) is missing",
    "v = 1 not w = 1", "v = 1 AND w = 1", "NOT v = 1", "(not v) = 1 = 1",
    "v = 1 and and",
]


@pytest.mark.parametrize("condition", BAD)
def test_bad_conditions(condition):
    assert_result(condition, 1, "error line 5: bad query\n\n")


NAMES = [
    "not = 1",
    "not not = 2",
    "not + 1 = 2",
    "not - 1 = 0",
    "(not) = 1",
    "not is not missing",
    "not not is missing",
    "and = 2 and or = 3",
    "not and = 3 or or = 3",
    "not is = 3 and is = 4",
    "not is is missing",
]


@pytest.mark.parametrize("condition", NAMES)
def test_words_are_still_names(condition):
    text = "table t\nnot, and, or, is\n1, 2, 3, 4\nend\n"
    expected = "not,and,or,is\n1,2,3,4\n\n"
    assert run(text + f"from t | where {condition}\n") == (0, expected)


LONG = [
    "not " * 20000 + "v = 0",
    "(" * 20000 + "v = 0" + ")" * 20000,
    "(" * 20000 + "v" + ")" * 20000 + " = 0",
    " and ".join(["v = 0"] * 20000),
    " or ".join(["v = 1"] * 20000 + ["v = 0"]),
]


LONG_IDS = ["not", "condition parentheses", "value parentheses", "and", "or"]


@pytest.mark.parametrize("condition", LONG, ids=LONG_IDS)
def test_long_and_deep_conditions(condition):
    assert_result(condition, 0, "v,w\n0,x\n\n")
