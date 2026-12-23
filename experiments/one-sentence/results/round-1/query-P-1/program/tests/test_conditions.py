import pytest
from test_main import run

PEOPLE = (
    "table people\nname, age, city\n"
    "Ann, 31, Rome\nBo, 40, Oslo\nCy, 50,\nDi, 20, Rome\nEd, , Paris\nend\n"
)


def names(condition):
    query = f"from people | where {condition} | select name\n"
    out, code = run(PEOPLE + query)
    assert code == 0, out
    return out.split("\n")[1:-2]


def test_example_of_the_requirement():
    condition = 'age > 30 and not (city = "Oslo" or city is missing)'
    assert names(condition) == ["Ann"]


EXAMPLES = [
    ("age > 30 and age < 50", ["Ann", "Bo"]),
    ("age < 30 or age > 40", ["Cy", "Di"]),
    ("not age > 30", ["Di", "Ed"]),
    ("not not age > 30", ["Ann", "Bo", "Cy"]),
    ("not age is missing", ["Ann", "Bo", "Cy", "Di"]),
    ("not age is not missing", ["Ed"]),
    # `not` before `and` before `or`
    ('not age = 31 and city = "Rome"', ["Di"]),
    ('not (age = 31 and city = "Rome")', ["Bo", "Cy", "Di", "Ed"]),
    ('age = 20 or age > 30 and city = "Oslo"', ["Bo", "Di"]),
    ('age > 30 and city = "Oslo" or age = 20', ["Bo", "Di"]),
    ('(age = 20 or age > 30) and city = "Oslo"', ["Bo"]),
    ("age = 20 or age = 31 or age = 50", ["Ann", "Cy", "Di"]),
    ("age > 0 and age > 30 and age > 45", ["Cy"]),
    ('not (age > 30 or city = "Rome") and not age = 1', ["Ed"]),
    # parentheses of conditions and of calculations
    ("((age = 31))", ["Ann"]),
    ("(age) = 31", ["Ann"]),
    ("((age)) is missing", ["Ed"]),
    ("((age) = 31)", ["Ann"]),
    ("(age + 1) * 2 = 64", ["Ann"]),
    ("((age + 1) * 2 = 64 or (age) -1 = 19)", ["Ann", "Di"]),
    ("(age - 1) -1 = 29 or ((age -1) = (19))", ["Ann", "Di"]),
    ("not (age) > 30 and (age) is not missing", ["Di"]),
]


@pytest.mark.parametrize("condition, expected", EXAMPLES)
def test_conditions(condition, expected):
    assert names(condition) == expected


LONG_AND_DEEP = [
    "(" * 3000 + "age = 31" + ")" * 3000,
    "not " * 3000 + "age = 31",
    "(" * 3000 + "age" + ")" * 3000 + " = 31",
    " or ".join(["age = 31"] * 3000),
    " and ".join(["age = 31"] * 3000),
    "(age = 31 and " * 3000 + "age = 31" + ")" * 3000,
]


@pytest.mark.parametrize("condition", LONG_AND_DEEP)
def test_long_and_deep_conditions(condition):
    assert names(condition) == ["Ann"]


@pytest.mark.parametrize("word", ["and", "or", "not", "is", "missing"])
@pytest.mark.parametrize(
    "condition, kept",
    [
        ("{0} = 1", "1"),
        ("{0} -1 = 0", "1"),
        ("{0} - 1 = 0", "1"),
        ("{0} + 1 > 2", "2"),
        ("({0}) = 1", "1"),
        ("{0} is missing", ""),
        ("{0} is not missing and {0} < 2", "1"),
        ("not {0} = 1 and not {0} is missing", "2"),
        ("{0} = 1 or {0} = 1 and {0} = 1", "1"),
        ("not ({0} != 1 or {0} is missing)", "1"),
    ],
)
def test_words_can_name_columns(word, condition, kept):
    if word == "not" and condition == "{0} -1 = 0":
        return  # `not -1 = 0` negates, as tested below
    table = f"table t\n{word}, k\n1, a\n2, b\n, c\nend\n"
    query = f"from t | where {condition.format(word)} | select {word}\n"
    out, code = run(table + query)
    assert code == 0, out
    assert out.split("\n")[1:-2] == [kept]


def test_not_before_a_negative_number_negates():
    assert names("not -1 = 0") == ["Ann", "Bo", "Cy", "Di", "Ed"]
    assert names("not -1 < age") == ["Ed"]


BAD_CONDITIONS = [
    "age = 1 and",
    "and age = 1",
    "age = 1 or or",
    "not",
    "not (age)",
    "(age)",
    "()",
    "(age = 1",
    "age = 1)",
    "((age = 1) or age = 2",
    "(age = 1) = 1",
    "(age = 1) is missing",
    "(age = 1) + 1 = 2",
    "(age = 1) -1 = 2",
    "(age = 1) (age = 2)",
    "age = (age = 1)",
    "age = 1 not age = 2",
    "age = 1 AND age = 2",
    "NOT age = 1",
    "age = not age = 1",
    "age (= 1)",
]


@pytest.mark.parametrize("condition", BAD_CONDITIONS)
def test_bad_condition(condition):
    out = run(f"{PEOPLE}from people | where {condition}\n")
    assert out == ("error line 9: bad query\n\n", 1)


DECIDED_BY_THE_LEFT = [
    "age = 0 and name * 2 = 1",
    "age > 0 or name + 1 = 1",
    "not (age > 0 or name * 2 = 1)",
    "age = 0 and (name * 2 = 1 or name + 1 = 1) and name * 2 = 1",
    "age > 0 or age = 0 and name * 2 = 1 or name * 2 = 1",
]


@pytest.mark.parametrize("condition", DECIDED_BY_THE_LEFT)
def test_decided_right_side_is_not_worked_out(condition):
    out = run(f"table t\nname, age\nAnn, 3\nend\nfrom t | where {condition}\n")
    assert out[1] == 0, out


@pytest.mark.parametrize(
    "condition, complaint",
    [
        ("age > 0 and name * 2 = 1", "not a number: Ann"),
        ("age = 0 or name + 1 = 1", "not a number: Ann"),
        ("name + 1 = 1 or x = 1", "unknown column x"),
        ("age = 0 and age = 0 or name - 1 = 1", "not a number: Ann"),
        ("age = 0 and x = 1", "unknown column x"),
        ("age > 0 or not x is missing", "unknown column x"),
        ("x = 1 and y = 1", "unknown column x"),
    ],
)
def test_errors(condition, complaint):
    out = run(f"table t\nname, age\nAnn, 3\nend\nfrom t | where {condition}\n")
    assert out == (f"error line 5: {complaint}\n\n", 1)


def test_right_side_is_decided_row_by_row():
    text = "table t\na\n0\n2\nend\nfrom t | where a != 0 and 2 / a = 1\n"
    assert run(text) == ("a\n2\n\n", 0)


@pytest.mark.parametrize(
    "condition, kept",
    [
        ("1 / a = 1 / a", "2\n"),
        ("1 / a != 1", "2\n"),
        ("1 / a is missing", "0\n"),
        ("1 / a > 0 or a = 0", "0\n2\n"),
    ],
)
def test_division_by_zero_in_conditions(condition, kept):
    text = f"table t\na\n0\n2\nend\nfrom t | where {condition}\n"
    assert run(text) == (f"a\n{kept}\n", 0)
