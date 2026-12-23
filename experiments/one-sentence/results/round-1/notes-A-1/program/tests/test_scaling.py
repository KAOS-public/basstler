import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def run(arguments, text):
    done = subprocess.run(
        [sys.executable, str(MAIN), *arguments],
        input=text.encode(),
        capture_output=True,
    )
    return done.stdout.decode(), done.stderr.decode(), done.returncode


def test_scale_example():
    text = "# Soup\nserves: 4\n- water: 1 l\n- salt\n"
    shown = "# Soup\nserves: 6\n- water: 1.5 l\n- salt\n"
    assert run(["scale", "6"], text) == (shown, "", 0)


def test_each_recipe_is_scaled_from_its_own_servings():
    text = (
        "# Soup\nserves: 2\n- egg: 1\n> Boil 2 eggs.\n"
        "# Tea\nserves: 8\n- water: 2000 ml"
    )
    shown = (
        "# Soup\nserves: 4\n- egg: 2\n> Boil 2 eggs.\n"
        "\n# Tea\nserves: 4\n- water: 1000 ml\n"
    )
    assert run(["scale", "4"], text) == (shown, "", 0)


@pytest.mark.parametrize(
    "serves, wanted, written, printed",
    [
        ("3", "1", "1", "0.33"),
        # Calculated exactly; only the result is rounded.
        ("3", "3000", "1/3", "333.33"),
        ("1000", "1", "1", "0.01"),
        ("4", "4", "1 1/2", "1.5"),
        ("1", "9" * 5000, "1", "9" * 5000),
        ("9" * 5000, "9" * 5000, "2", "2"),
    ],
)
def test_scaled_amount(serves, wanted, written, printed):
    text = f"# Soup\nserves: {serves}\n- milk: {written}"
    shown = f"# Soup\nserves: {wanted}\n- milk: {printed}\n"
    assert run(["scale", wanted], text) == (shown, "", 0)


@pytest.mark.parametrize("text", ["", " \n\t\n"])
def test_scale_without_recipes(text):
    assert run(["scale", "2"], text) == ("nothing\n", "", 0)


@pytest.mark.parametrize(
    "servings",
    [
        "",
        "0",
        "04",
        "-1",
        "+1",
        "1.5",
        "1/2",
        "1 1/2",
        " 4",
        "4 ",
        "4\n",
        "four",
        "1_000",
        "\u0663",
    ],
)
@pytest.mark.parametrize("text", ["# Soup\nserves: 4", "water", "# Soup"])
def test_bad_servings(servings, text):
    assert run(["scale", servings], text) == ("", "usage: bad servings\n", 2)


def test_first_recipe_without_serves_is_named():
    text = "# Soup\nserves: 4\n# Green \t Tea\n- water\n# Bread"
    message = "cannot: no serves in Green Tea\n"
    assert run(["scale", "2"], text) == (message, "", 3)


def test_wrong_line_goes_before_missing_serves():
    message = "line 2: unknown line\n"
    assert run(["scale", "2"], "# Soup\nwater") == (message, "", 1)
