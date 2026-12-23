import pytest

from test_optional import assert_answers

TEXT = """+ flour: 100 g
# Soup
serves: 2
- water: 1 l
- Salt
- parsley: 5 g ?
# Apple  cake
serves: 12
- flour: 600 g
- egg: 3
- @Dough: 2
# Dough
serves: 4
- Egg: 2
- water: 100 ml
# Bare
- salt
# A=B
serves: 1
- x: 1
"""


def assert_plans(arguments, output, exit_code=0, text=TEXT):
    assert_answers(("plan", *arguments), output, exit_code, text=text)


@pytest.mark.parametrize(
    "arguments, output",
    [
        (
            ("Soup=4", "Apple cake=12"),
            "egg: 4\nflour: 500 g\nSalt\nwater: 2.05 l\n",
        ),
        (("soup=1", " SOUP =3"), "Salt\nwater: 2 l\n"),
        (("Dough=2",), "Egg: 1\nwater: 50 ml\n"),
        (("Apple cake=12", "Dough=4"), "egg: 6\nflour: 500 g\nwater: 150 ml\n"),
        # What is at home is taken away once from the whole.
        (("Apple cake=2", "Apple cake=2"), "egg: 1.33\nflour: 100 g\nwater: 16.67 ml\n"),
        (("A=B=3",), "x: 3\n"),
    ],
)
def test_shopping_list(arguments, output):
    assert_plans(arguments, output)


def test_optional_reference_brings_nothing():
    text = "# A\nserves: 1\n- @B: 1 ?\n# B\nserves: 1\n- egg: 1"
    assert_plans(["A=1"], "nothing\n", text=text)
    assert_plans(["A=1", "B=2"], "egg: 2\n", text=text)


@pytest.mark.parametrize(
    "argument, message",
    [
        ("Soup", "bad argument"),
        ("", "bad argument"),
        ("=4", "bad argument"),
        (" \t=4", "bad argument"),
        ("=x", "bad argument"),
        ("--all", "bad argument"),
        ("Soup=", "bad servings"),
        ("Soup=0", "bad servings"),
        ("Soup=04", "bad servings"),
        ("Soup= 4", "bad servings"),
        ("Soup=4 ", "bad servings"),
        ("Soup=1.5", "bad servings"),
        ("Soup=4=x", "bad servings"),
    ],
)
def test_wrong_arguments(argument, message):
    assert_plans([argument], f"usage: {message}\n", 2, text="bad")
    assert_plans(["Nope=1", argument, "x"], f"usage: {message}\n", 2)


def test_missing_argument():
    assert_plans([], "usage: missing argument\n", 2, text="bad")


@pytest.mark.parametrize(
    "arguments, message",
    [
        (("Soup=1", "no \t Pie=1", "Bare=1"), "no recipe no Pie"),
        (("bARE=1", "Nope=1"), "no serves in Bare"),
    ],
)
def test_first_faulty_recipe(arguments, message):
    assert_plans(arguments, f"cannot: {message}\n", 3)


def test_wrong_text_goes_before_missing_recipe():
    assert_plans(["Nope=1"], "line 1: unknown line\n", 1, text="bad")


@pytest.mark.parametrize(
    "arguments, output, exit_code",
    [
        (("Nope=1", "Bare=1", "Soup=2", "--only", "soup"), "Salt\nwater: 1 l\n", 0),
        (("Soup=2", "--only", "Dough"), "nothing\n", 0),
        (("Apple cake=6", "--only", "Apple cake"), "egg: 2\nflour: 200 g\nwater: 25 ml\n", 0),
        (("Bare=1", "--only", "Bare"), "cannot: no serves in Bare\n", 3),
        (("Soup=1", "--only", "Nope"), "cannot: no recipe Nope\n", 3),
    ],
)
def test_only(arguments, output, exit_code):
    assert_plans(arguments, output, exit_code)
