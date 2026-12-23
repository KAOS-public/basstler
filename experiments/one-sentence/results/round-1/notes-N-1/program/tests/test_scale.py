import pytest

from main import scale
from recipes import parse
from test_main import run


def assert_scales(text, servings, output, exit_code=0):
    result = run(text, "scale", servings)
    assert result.stdout.decode("utf-8") == output
    assert result.stderr == b""
    assert result.returncode == exit_code


def test_example_of_the_requirement():
    assert_scales(
        "# Soup\nserves: 4\n- water: 1 l\n- salt\n",
        "6",
        "# Soup\nserves: 6\n- water: 1.5 l\n- salt\n",
    )


def test_every_recipe_is_divided_by_its_own_servings():
    assert_scales(
        "#  Pea \t soup\nserves:2\n-egg:3\n> Boil  3 eggs.\n# Tea\nserves: 8\n- water: 1 1/2 cup\n",
        "4",
        "# Pea soup\nserves: 4\n- egg: 6\n> Boil  3 eggs.\n\n"
        "# Tea\nserves: 4\n- water: 0.75 cup\n",
    )


@pytest.mark.parametrize(
    "amount, serves, servings, printed",
    [
        # Exact: rounding first would give 0.99 or 0.
        ("1/3", 1, 3, "1"),
        ("0.001", 1, 1000, "1"),
        ("1", 8, 1, "0.13"),
        ("1", 1000, 1, "0.01"),
        ("1000 g", 1, 2, "2000 g"),
    ],
)
def test_amounts(amount, serves, servings, printed):
    recipes = parse(f"# A\nserves: {serves}\n- x: {amount}")
    assert scale(recipes, servings)[-1] == f"- x: {printed}"


def test_recipes_are_not_changed():
    text = "# A\nserves: 1\n- x: 1"
    recipes = parse(text)
    scale(recipes, 5)
    assert recipes == parse(text)


def test_very_many_servings():
    many = "7" * 5000
    assert_scales("# A\nserves: 1", many, f"# A\nserves: {many}\n")


@pytest.mark.parametrize("text", ["", " \n"])
def test_no_recipes(text):
    assert_scales(text, "2", "nothing\n")


@pytest.mark.parametrize("text", ["# A\nserves: 1", "bad"])
@pytest.mark.parametrize(
    "servings",
    ["", "0", "04", "-1", "+1", "1.5", "2.0", "1/2", " 4", "4 ", "4\n", "x", "٤", "1_0"],
)
def test_bad_servings(text, servings):
    assert_scales(text, servings, "usage: bad servings\n", exit_code=2)


@pytest.mark.parametrize(
    "arguments, output",
    [
        (("scale",), "usage: missing argument\n"),
        (("scale", "x", "2"), "usage: too many arguments\n"),
    ],
)
def test_argument_count(arguments, output):
    result = run("bad", *arguments)
    assert result.stdout.decode("utf-8") == output
    assert result.returncode == 2


def test_first_recipe_without_serves():
    assert_scales(
        "# A\nserves: 1\n# Pea  \t Soup\n- salt\n# C\n",
        "2",
        "cannot: no serves in Pea Soup\n",
        exit_code=3,
    )


def test_wrong_text_goes_before_missing_serves():
    assert_scales("# A\nbad", "2", "line 2: unknown line\n", exit_code=1)
