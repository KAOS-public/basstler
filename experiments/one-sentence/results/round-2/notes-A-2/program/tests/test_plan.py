import pytest
from test_main import assert_output, run_main

TEXT = (
    "+ flour: 100 g\n+ salt\n"
    "# Soup\nserves: 2\n- water: 1 l\n- salt\n- cream: 100 ml ?\n"
    "# Apple cake\nserves: 6\n- Flour: 300 g\n- water: 100 ml\n- @Glaze: 1\n"
    "# Glaze\nserves: 2\n- sugar: 50 g\n"
    "# Bread\n- yeast\n"
)


def assert_plan(arguments, output, exit_code=0, text=TEXT):
    result = run_main(["plan", *arguments], text.encode())
    assert result.stdout.decode() == output
    assert result.returncode == exit_code


def test_plan_scales_gathers_and_takes_away_home_once():
    output = "Flour: 500 g\nsugar: 50 g\nwater: 2.2 l\n"
    assert_plan(["Soup=4", "Apple cake=12"], output)


def test_servings_of_a_repeated_recipe_are_added():
    assert_plan(["Soup=1", " SOUP =3"], "water: 2 l\n")


def test_contained_recipe_can_also_be_named():
    output = "Flour: 200 g\nsugar: 75 g\nwater: 100 ml\n"
    assert_plan(["Glaze=2", "apple  cake=6"], output)


def test_spelling_is_the_first_in_the_text_not_in_the_call():
    text = "# A\nserves: 1\n- Egg\n# B\nserves: 1\n- egg\n"
    assert_plan(["B=1", "A=1"], "Egg\n", text=text)


def test_last_equals_sign_separates():
    assert_plan(["a=b=2"], "egg: 2\n", text="# a=b\nserves: 1\n- egg: 1\n")


def test_nothing_to_buy():
    assert_plan(["A=1"], "nothing\n", text="+ egg\n# A\nserves: 1\n- egg\n")


def test_only_counts_the_one_recipe():
    assert_plan(["Soup=2", "Glaze=2", "--only", "glaze"], "sugar: 50 g\n")
    assert_plan(["Soup=2", "--only", "Glaze"], "nothing\n")


@pytest.mark.parametrize(
    "arguments, output",
    [
        (["  Green   tea =1"], "cannot: no recipe Green tea\n"),
        (["bread=1"], "cannot: no serves in Bread\n"),
        (["Soup=1", "Bread=1", "Tea=1"], "cannot: no serves in Bread\n"),
        (["Tea=1", "Bread=1"], "cannot: no recipe Tea\n"),
        (["Bread=1", "--only", "Soup"], "cannot: no serves in Bread\n"),
    ],
)
def test_first_faulty_recipe(arguments, output):
    assert_plan(arguments, output, 3)


@pytest.mark.parametrize(
    "arguments, message",
    [
        ([], "missing argument"),
        (["Soup"], "bad argument"),
        (["4"], "bad argument"),
        (["=4"], "bad argument"),
        ([" \t =4"], "bad argument"),
        (["=x"], "bad argument"),
        (["Soup="], "bad servings"),
        (["Soup=0"], "bad servings"),
        (["Soup=04"], "bad servings"),
        (["Soup= 4"], "bad servings"),
        (["Soup=4 "], "bad servings"),
        (["Soup=1.5"], "bad servings"),
        (["Soup=1", "Soup=x", "y"], "bad servings"),
        (["Soup=1", "y", "Soup=x"], "bad argument"),
    ],
)
def test_bad_call(arguments, message):
    result = run_main(["plan", *arguments], b"bad")
    assert result.returncode == 2
    assert result.stdout == b""
    assert result.stderr == f"usage: {message}\n".encode()


def test_wrong_text_is_reported():
    assert_output("plan Tea=1", "bad\nbad\n", "line 1: unknown line\n", 1)
