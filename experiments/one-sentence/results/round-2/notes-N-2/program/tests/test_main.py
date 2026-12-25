import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"
SOUP = "# Soup\n- water\n> Boil it.\n"


def run(command, data):
    return call([command], data)


def call(arguments, data):
    result = subprocess.run(
        [sys.executable, str(MAIN), *arguments], input=data, capture_output=True
    )
    return result.stdout, result.returncode


@pytest.mark.parametrize("text", ["", "\n \t\n", SOUP, "# A\n# B", "#Soup\n-water\n>Boil"])
def test_check_accepts(text):
    assert run("check", text.encode()) == (b"ok\n", 0)


def test_titles_in_text_order():
    text = SOUP + "\n \t#\t  Bread  \t\n#Apple pie\n## Two marks\n"
    assert run("titles", text.encode()) == (b"Soup\nBread\nApple pie\n# Two marks\n", 0)


@pytest.mark.parametrize("text", ["", "\n\n  \t\n"])
def test_titles_without_recipes(text):
    assert run("titles", text.encode()) == (b"nothing\n", 0)


@pytest.mark.parametrize("command", ["titles", "show", "names", "buy", "json"])
@pytest.mark.parametrize(
    "text, message",
    [
        ("water", "line 1: unknown line"),
        ("# Soup\n\n  \nwater\n-", "line 4: unknown line"),
        ("#", "line 1: missing text"),
        ("# Soup\n -\t \n", "line 2: missing text"),
        ("# Soup\n>", "line 2: missing text"),
        ("-", "line 1: missing text"),
        ("- water", "line 1: no recipe yet"),
        ("- : 0", "line 1: no recipe yet"),
        ("# A\n- : 3", "line 2: missing name"),
        ("# A\n-:", "line 2: missing name"),
        ("# A\n- : x", "line 2: missing name"),
        ("# A\n- flour:", "line 2: bad amount"),
        ("# A\n- egg: 0\nx", "line 2: bad amount"),
        ("\n> Boil it.\n# Soup", "line 2: no recipe yet"),
        # Only spaces and tabs are blanks, and only "\n" ends a line.
        ("\f", "line 1: unknown line"),
        ("# A\u2028B\nx", "line 2: unknown line"),
        ("# A\rB\nx", "line 2: unknown line"),
    ],
)
def test_first_wrong_line(command, text, message):
    assert run(command, text.encode()) == (f"{message}\n".encode(), 1)


def test_show_prints_tidily():
    text = (
        "\n#Soup \n>Boil it.\n-water  :2 \t l\n  -  salt\n> \t Serve: hot.\n"
        "- egg:\t3\n\n\n# Tea\n# Toast\n> Toast."
    )
    tidy = (
        "# Soup\n- water: 2 l\n- salt\n- egg: 3\n> Boil it.\n> Serve: hot.\n"
        "\n# Tea\n\n# Toast\n> Toast.\n"
    )
    assert run("show", text.encode()) == (tidy.encode(), 0)
    assert run("show", tidy.encode()) == (tidy.encode(), 0)


@pytest.mark.parametrize(
    "written, printed",
    [
        ("0.5 l", "0.5 l"),
        ("1/2 cup", "0.5 cup"),
        ("1 1/2 cup", "1.5 cup"),
        ("2.50", "2.5"),
        ("3.00 g", "3 g"),
        ("1/3", "0.33"),
        ("1/8", "0.13"),
        ("4/2", "2"),
        ("0.001 g", "0.01 g"),
        ("1/1000", "0.01"),
        ("9" * 5000, "9" * 5000),
    ],
)
def test_show_prints_amounts_as_decimals(written, printed):
    result = run("show", f"# A\n- x: {written}".encode())
    assert result == (f"# A\n- x: {printed}\n".encode(), 0)


@pytest.mark.parametrize("text", ["", "\n \t\n"])
def test_show_without_recipes(text):
    assert run("show", text.encode()) == (b"nothing\n", 0)


def test_show_prints_information_below_the_title():
    text = "#Soup\n\n  serves \t:4  \n-water: 2 l\n> Boil.\n# Tea\nserves:  1"
    tidy = "# Soup\nserves: 4\n- water: 2 l\n> Boil.\n\n# Tea\nserves: 1\n"
    assert run("show", text.encode()) == (tidy.encode(), 0)
    assert run("show", tidy.encode()) == (tidy.encode(), 0)


@pytest.mark.parametrize(
    "command, output",
    [("check", "ok"), ("titles", "Soup"), ("names", "salt"), ("buy", "salt")],
)
def test_information_does_not_change_other_commands(command, output):
    data = b"# Soup\nserves: 4\n- salt\n"
    assert run(command, data) == (f"{output}\n".encode(), 0)


def test_text_bytes_pass_through():
    data = "# Crème brûlée\n".encode() + b"# \xff\n"
    assert run("titles", data) == ("Crème brûlée\n".encode() + b"\xff\n", 0)


@pytest.mark.parametrize(
    "arguments, message",
    [
        ([], "usage: missing command"),
        ([""], "usage: unknown command "),
        (["bake"], "usage: unknown command bake"),
        (["bake", "a", "b"], "usage: unknown command bake"),
        (["Check"], "usage: unknown command Check"),
        (["check", "x"], "usage: too many arguments"),
        (["titles", ""], "usage: too many arguments"),
        (["show", "x", "y"], "usage: too many arguments"),
        (["names", "x"], "usage: too many arguments"),
        (["buy", "x"], "usage: bad argument"),
        (["json", "x"], "usage: too many arguments"),
    ],
)
@pytest.mark.parametrize("text", [SOUP, "wrong"])
def test_wrong_call_comes_before_wrong_text(arguments, message, text):
    assert call(arguments, text.encode()) == (f"{message}\n".encode(), 2)


@pytest.mark.parametrize(
    "command, output",
    [
        ("titles", "Apple PIE\n"),
        ("show", "# Apple PIE\n- Olive Oil: 1 l\n- olive oil\n> Mix  \t well.\n"),
    ],
)
def test_names_are_printed_with_single_spaces(command, output):
    text = "#  Apple \t PIE\n- Olive   Oil :1 l\n- olive\toil\n> Mix  \t well."
    # Steps are not names, so their blanks stay.
    assert run(command, text.encode()) == (output.encode(), 0)


@pytest.mark.parametrize("command", ["titles", "show"])
def test_duplicate_title(command):
    text = "# Apple pie\n- egg\n# APPLE \t PIE\nwrong"
    assert run(command, text.encode()) == (b"line 3: duplicate title\n", 1)


def test_names_lists_each_ingredient_once_in_its_first_spelling():
    text = "# B\n- Olive  Oil: 1 l\n- salt\n# A\n- olive oil\n- SALT: 2 g\n- egg: 1\n"
    assert run("names", text.encode()) == (b"egg\nOlive Oil\nsalt\n", 0)


def test_names_are_sorted_in_small_letters_by_unicode_number():
    ordered = ["_x", "oil", "Oil \t cake", "oil-cake", "Oilcake", "zest", "äpple"]
    text = "# A\n" + "".join(f"- {name}\n" for name in reversed(ordered))
    output = "".join(f"{name}\n" for name in ordered).replace(" \t ", " ")
    assert run("names", text.encode()) == (output.encode(), 0)


@pytest.mark.parametrize("text", ["", "\n \t\n", "# Tea\n> Steep.\n# Toast"])
def test_names_without_ingredients(text):
    assert run("names", text.encode()) == (b"nothing\n", 0)


def test_buy_gathers_all_recipes():
    text = (
        "# Soup\n- water: 2 l\n- salt\n- egg: 1\n"
        "# Cake\n- flour: 1/2 kg\n- egg: 3\n- water: 1 cup\n- salt: 2 g\n"
    )
    output = "egg: 4\nflour: 500 g\nsalt: 2 g\nwater: 1 cup\nwater: 2 l\n"
    assert run("buy", text.encode()) == (output.encode(), 0)


@pytest.mark.parametrize(
    "ingredients, output",
    [
        # Without a unit is a sum of its own, and comes first.
        (["x: 1 g", "x: 2", "x", "x: 3", "x: 4 g"], "x: 5\nx: 5 g\n"),
        (["salt", "SALT"], "salt\n"),
        # The first place counts for the spelling, with or without an amount.
        (["Olive  Oil", "olive oil: 1 l", "OLIVE OIL: 2"], "Olive Oil: 2\nOlive Oil: 1 l\n"),
        (["Egg: 1 g", "egg", "EGG: 1 g"], "Egg: 2 g\n"),
        # Sums are exact; only the result is rounded.
        (["a: 1/3", "a: 1/3", "a: 1/3"], "a: 1\n"),
        (["a: 0.004", "a: 0.004"], "a: 0.01\n"),
        (["a: 0.001"], "a: 0.01\n"),
    ],
)
def test_buy_adds_up(ingredients, output):
    # Each ingredient stands in a recipe of its own, and then all in one.
    apart = "".join(f"# {number}\n- {one}\n" for number, one in enumerate(ingredients))
    together = "# A\n" + "".join(f"- {one}\n" for one in ingredients)
    for text in (apart, together):
        assert run("buy", text.encode()) == (output.encode(), 0)


@pytest.mark.parametrize("text", ["", "# Tea\n> Steep.\n# Toast"])
def test_buy_without_ingredients(text):
    assert run("buy", text.encode()) == (b"nothing\n", 0)
