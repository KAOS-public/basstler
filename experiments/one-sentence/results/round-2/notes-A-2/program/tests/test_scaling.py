import pytest
from test_main import assert_output, run_main


def test_scale_example():
    text = "# Soup\nserves: 4\n- water: 1 l\n- salt\n"
    assert_output("scale 6", text, "# Soup\nserves: 6\n- water: 1.5 l\n- salt\n")


def test_scale_uses_the_servings_of_each_recipe():
    text = (
        "#Soup\nserves: 2\n-water: 1 1/2 l\n>Boil 2 min.\n"
        "# Cake\nserves:12\n- egg: 3\n- flour: 1000 g\n"
    )
    output = (
        "# Soup\nserves: 4\n- water: 3 l\n> Boil 2 min.\n\n"
        "# Cake\nserves: 4\n- egg: 1\n- flour: 333.33 g\n"
    )
    assert_output("scale 4", text, output)


@pytest.mark.parametrize(
    "servings, written, shown",
    [
        ("1", "1000 ml", "333.33 ml"),
        ("2", "1000 ml", "666.67 ml"),
        ("3", "0.335", "0.34"),  # not rounded before the calculation
        ("1", "0.001", "0.01"),
        ("300", "0.001", "0.1"),
    ],
)
def test_scale_rounds_only_the_result(servings, written, shown):
    text = f"# Soup\nserves: 3\n- milk: {written}\n"
    output = f"# Soup\nserves: {servings}\n- milk: {shown}\n"
    assert_output(f"scale {servings}", text, output)


def test_scale_with_very_long_numbers():
    long = "1" + "0" * 5000
    text = "# Soup\nserves: 1\n- water: 2\n"
    output = f"# Soup\nserves: {long}\n- water: 2{'0' * 5000}\n"
    assert_output(f"scale {long}", text, output)


def test_scale_without_recipes():
    assert_output("scale 2", "\n", "nothing\n")


def test_scale_names_the_first_recipe_without_serves():
    text = "# A\nserves: 1\n# Apple  pie\n- egg: 1\n# C\n"
    assert_output("scale 2", text, "cannot: no serves in Apple pie\n", 3)


def test_wrong_text_goes_before_missing_serves():
    assert_output("scale 2", "# A\n# B\nbad\n", "line 3: unknown line\n", 1)


@pytest.mark.parametrize(
    "servings",
    ["", "0", "04", "-1", "+1", "1.5", "1/2", "1_000", " 4", "4 ", "4\n", "x", "\u0663"],
)
def test_scale_bad_servings(servings):
    result = run_main(["scale", servings], b"bad")
    assert result.returncode == 2
    assert result.stdout == b""
    assert result.stderr == b"usage: bad servings\n"


def test_scale_missing_argument():
    result = run_main(["scale"], b"bad")
    assert result.returncode == 2
    assert result.stderr == b"usage: missing argument\n"
