import pytest

from test_main import call


def scale(servings, text):
    return call(["scale", servings], text.encode())


def test_scale_calculates_amounts_and_serves():
    assert scale("6", "# Soup\nserves: 4\n- water: 1 l\n- salt\n") == (
        b"# Soup\nserves: 6\n- water: 1.5 l\n- salt\n",
        0,
    )
    # Numbers in steps are not amounts.
    text = "#Soup\nserves:4\n> Boil 4 min.\n"
    assert scale("6", text) == (b"# Soup\nserves: 6\n> Boil 4 min.\n", 0)


def test_scale_uses_the_servings_of_each_recipe():
    text = "# A\nserves: 2\n- egg: 1\n# B\nserves: 8\n- egg: 1 g\n"
    output = b"# A\nserves: 4\n- egg: 2\n\n# B\nserves: 4\n- egg: 0.5 g\n"
    assert scale("4", text) == (output, 0)


@pytest.mark.parametrize(
    "written, serves, wanted, printed",
    [
        # Exact: rounding 1/3 before multiplying would give 0.99.
        ("1/3", "1", "3", "1"),
        ("1", "8", "1", "0.13"),
        ("1", "1000", "1", "0.01"),
        ("1 1/2 cup", "3", "2", "1 cup"),
        ("1", "1", "9" * 5000, "9" * 5000),
    ],
)
def test_scaled_amounts_are_exact_and_rounded(written, serves, wanted, printed):
    result = scale(wanted, f"# A\nserves: {serves}\n- x: {written}\n")
    assert result == (f"# A\nserves: {wanted}\n- x: {printed}\n".encode(), 0)


def test_scale_without_recipes():
    assert scale("2", "") == (b"nothing\n", 0)


@pytest.mark.parametrize(
    "servings", ["", "0", "04", "-1", "+1", "1.5", "1/2", " 2", "2 ", "2\n", "x", "\u0663"]
)
@pytest.mark.parametrize("text", ["# A\nserves: 1\n", "# A\n", "wrong"])
def test_bad_servings(servings, text):
    assert scale(servings, text) == (b"usage: bad servings\n", 2)


@pytest.mark.parametrize(
    "arguments, message",
    [
        (["scale"], "usage: missing argument"),
        (["scale", "x", "2"], "usage: too many arguments"),
    ],
)
def test_scale_argument_count(arguments, message):
    assert call(arguments, b"wrong") == (f"{message}\n".encode(), 2)


def test_first_recipe_without_serves():
    text = "# A\nserves: 1\n- x: 1\n# Apple \t pie\n# C\n"
    assert scale("2", text) == (b"cannot: no serves in Apple pie\n", 3)


def test_wrong_text_comes_before_missing_serves():
    assert scale("2", "# A\nwrong") == (b"line 2: unknown line\n", 1)
