import os
import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"
SOUP = "# Soup\n- water\n> Boil it.\n"
COMMANDS = [
    "check",
    "titles",
    "show",
    "names",
    "buy",
    "scale 2",
    "time",
    "json",
    "tags",
    "tagged quick",
    "stock",
]


def run(command, text, **env):
    done = subprocess.run(
        [sys.executable, str(MAIN), *command.split()],
        input=text.encode(),
        capture_output=True,
        env={**os.environ, **env},
    )
    return done.stdout.decode(), done.returncode


@pytest.mark.parametrize(
    "text", ["", "\n \t\n", SOUP, "# Soup", "#Soup\n-water\n>Boil"]
)
def test_check_accepts(text):
    assert run("check", text) == ("ok\n", 0)


def test_titles_in_text_order():
    text = "  # Soup \t\n- water\n\n#\t Bread\n> Bake.\n# Tea\n"
    assert run("titles", text) == ("Soup\nBread\nTea\n", 0)


@pytest.mark.parametrize("text", ["", "  \n\t\n"])
def test_titles_without_recipes(text):
    assert run("titles", text) == ("nothing\n", 0)


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize(
    "text, message",
    [
        ("water", "line 1: unknown line"),
        ("# Soup\n\n  \nwater\n-", "line 4: unknown line"),
        ("# Soup\n\f", "line 2: unknown line"),
        ("#", "line 1: missing text"),
        ("# Soup\n - \t", "line 2: missing text"),
        (">", "line 1: missing text"),
        ("\n- water", "line 2: no recipe yet"),
        ("> Boil it.\n# Soup", "line 1: no recipe yet"),
    ],
)
def test_first_wrong_line(command, text, message):
    expected = message + "\n"
    if command == "check" and text.endswith("water\n-"):
        expected += "line 5: missing text\n"
    assert run(command, text) == (expected, 1)


def test_text_outside_ascii_in_any_locale():
    env = {"LC_ALL": "C", "PYTHONIOENCODING": "ascii"}
    assert run("titles", "# Crème brûlée\n", **env) == ("Crème brûlée\n", 0)


@pytest.mark.parametrize(
    "line, shown",
    [
        ("- salt", "- salt"),
        ("-egg:3", "- egg: 3"),
        (" -\t egg \t:\t 3 \t", "- egg: 3"),
        ("- flour: 200 g", "- flour: 200 g"),
        ("- flour: 10 \t  kg", "- flour: 10 kg"),
        ("- olive  oil : 2 tbsp", "- olive oil: 2 tbsp"),
        ("- Olive \t\t OIL", "- Olive OIL"),
        ("- a\u00a0\u00a0b", "- a\u00a0\u00a0b"),
        ("- rice: " + "9" * 5000, "- rice: " + "9" * 5000),
    ],
)
def test_show_ingredient(line, shown):
    assert run("show", f"# Soup\n{line}") == (f"# Soup\n{shown}\n", 0)


def test_show_groups_and_separates_recipes():
    text = "\n#Soup\n>Boil it.\n-water:2 l\n\n\n> Serve: hot.\n- salt\n#  Bread\n#Tea"
    shown = (
        "# Soup\n- water: 2 l\n- salt\n> Boil it.\n> Serve: hot.\n"
        "\n# Bread\n\n# Tea\n"
    )
    assert run("show", text) == (shown, 0)
    assert run("show", shown) == (shown, 0)


@pytest.mark.parametrize(
    "written, printed",
    [
        ("0.5 l", "0.5 l"),
        ("1/2 cup", "0.5 cup"),
        ("1 1/2 cup", "1.5 cup"),
        ("1 \t 1/2\tcup", "1.5 cup"),
        ("3/2", "1.5"),
        ("1 3/2", "2.5"),
        ("2.50", "2.5"),
        ("2.00 kg", "2 kg"),
        ("10.0", "10"),
        ("100", "100"),
        ("4/2", "2"),
        ("1/3", "0.33"),
        ("2/3", "0.67"),
        ("1/8", "0.13"),
        ("0.125", "0.13"),
        ("2.675", "2.68"),
        ("0.1249999999999999999999", "0.12"),
        ("1.005", "1.01"),
        ("1.999", "2"),
        ("0.005", "0.01"),
        ("0.001 g", "0.01 g"),
        ("1/1000", "0.01"),
        ("9" * 5000 + ".5", "9" * 5000 + ".5"),
        ("1/" + "9" * 5000, "0.01"),
        ("9" * 5000 + " 1/2", "9" * 5000 + ".5"),
    ],
)
def test_show_number(written, printed):
    shown = f"# Soup\n- milk: {printed}\n"
    assert run("show", f"# Soup\n- milk: {written}") == (shown, 0)
    assert run("show", shown) == (shown, 0)


@pytest.mark.parametrize("text", ["", " \n\t\n"])
def test_show_without_recipes(text):
    assert run("show", text) == ("nothing\n", 0)


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize(
    "line, message",
    [
        ("- :", "missing name"),
        ("- : 3", "missing name"),
        ("-\t:x", "missing name"),
        ("- flour:", "bad amount"),
        ("- flour: 200g", "bad amount"),
        ("- egg: 0", "bad amount"),
        ("- egg: 03", "bad amount"),
        ("- egg: -1", "bad amount"),
        ("- egg: 0.0", "bad amount"),
        ("- egg: 0.000 g", "bad amount"),
        ("- egg: 00.5", "bad amount"),
        ("- egg: 01.5", "bad amount"),
        ("- egg: .5", "bad amount"),
        ("- egg: 5.", "bad amount"),
        ("- egg: 1,5", "bad amount"),
        ("- egg: 1.5.0", "bad amount"),
        ("- egg: 1.5g", "bad amount"),
        ("- egg: 1/2cup", "bad amount"),
        ("- egg: 0/2", "bad amount"),
        ("- egg: 1/0", "bad amount"),
        ("- egg: 01/2", "bad amount"),
        ("- egg: 1/02", "bad amount"),
        ("- egg: 1 /2", "bad amount"),
        ("- egg: 1/ 2", "bad amount"),
        ("- egg: 1\t/\t2", "bad amount"),
        ("- egg: 1//2", "bad amount"),
        ("- egg: 1/2/3", "bad amount"),
        ("- egg: 1.5/2", "bad amount"),
        ("- egg: 1/1.5", "bad amount"),
        ("- egg: 0 1/2", "bad amount"),
        ("- egg: 01 1/2", "bad amount"),
        ("- egg: 1.5 1/2", "bad amount"),
        ("- egg: 1 0.5", "bad amount"),
        ("- egg: 1 2", "bad amount"),
        ("- egg: 1 1/2 1/2", "bad amount"),
        ("- egg: 1+1/2", "bad amount"),
        ("- egg: -0.5", "bad amount"),
        ("- egg: 1e3", "bad amount"),
        ("- egg: two", "bad amount"),
        ("- egg: \u0663", "bad amount"),
        ("- flour: 200 G", "bad amount"),
        ("- flour: 200 g.", "bad amount"),
        ("- flour: 200 µg", "bad amount"),
        ("- flour: 200 g flat", "bad amount"),
        ("- flour: 200\u00a0g", "bad amount"),
        ("- a: b: 3", "bad amount"),
    ],
)
def test_wrong_ingredient(command, line, message):
    expected = f"line 2: {message}\n"
    if command == "check":
        expected += "line 3: missing text\n"
    assert run(command, f"# Soup\n{line}\n-") == (expected, 1)


@pytest.mark.parametrize("line", ["- : 3", "- egg: 0"])
def test_older_message_goes_first(line):
    assert run("check", line) == ("line 1: no recipe yet\n", 1)


def test_names_are_printed_with_single_spaces():
    text = "# \t Tomato \t  SOUP \t\n- Olive\t\toil\n> Stir  it.\n"
    shown = "# Tomato SOUP\n- Olive oil\n> Stir  it.\n"
    assert run("show", text) == (shown, 0)
    assert run("titles", text) == ("Tomato SOUP\n", 0)


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize(
    "first, second",
    [
        ("Soup", "Soup"),
        ("Soup", "sOUP"),
        ("Olive Oil", "olive \t  oil"),
        ("Crème Brûlée", "CRÈME BRÛLÉE"),
        ("Straße", "STRAẞE"),
    ],
)
def test_duplicate_title(command, first, second):
    text = f"# {first}\n- salt\n# Bread\n#  {second} \nwater"
    expected = "line 4: duplicate title\n"
    if command == "check":
        expected += "line 5: unknown line\n"
    assert run(command, text) == (expected, 1)


@pytest.mark.parametrize(
    "first, second",
    [("Straße", "STRASSE"), ("Olive Oil", "OliveOil"), ("a b", "a\u00a0b")],
)
def test_different_titles(first, second):
    assert run("check", f"# {first}\n# {second}") == ("ok\n", 0)


def test_earlier_wrong_line_goes_before_duplicate_title():
    expected = "line 2: unknown line\nline 3: duplicate title\n"
    assert run("check", "# Soup\nwater\n# soup") == (expected, 1)


def test_ingredient_may_stand_several_times():
    text = "# Soup\n- Salt\n- salt\n# Bread\n- SALT\n"
    shown = "# Soup\n- Salt\n- salt\n\n# Bread\n- SALT\n"
    assert run("show", text) == (shown, 0)


def test_names_each_once_in_first_spelling():
    text = "# Soup\n- Water: 1 l\n- salt\n# Bread\n- SALT: 2 g\n-  water \n- Flour"
    assert run("names", text) == ("Flour\nsalt\nWater\n", 0)


def test_names_sorted_by_unicode_number_of_small_letters():
    written = ["éclair", "Zucchini", "ab", "a_b", "a b", "apple", "Ángel", "a"]
    text = "# Soup\n" + "".join(f"- {name}\n" for name in written)
    ordered = ["a", "a b", "a_b", "ab", "apple", "Zucchini", "Ángel", "éclair"]
    assert run("names", text) == ("".join(f"{name}\n" for name in ordered), 0)


def test_names_tidies_spaces_before_comparing():
    text = "# Soup\n- olive \t oil\n- Olive Oil"
    assert run("names", text) == ("olive oil\n", 0)


@pytest.mark.parametrize("text", ["", " \n\t\n", "# Soup", "# Soup\n> Boil.\n# Tea"])
def test_names_without_ingredients(text):
    assert run("names", text) == ("nothing\n", 0)


def test_buy_example():
    text = (
        "# Soup\n- water: 2 l\n- salt\n- egg: 1\n"
        "# Cake\n- flour: 1/2 kg\n- egg: 3\n- water: 1 cup\n- salt: 2 g\n"
    )
    bought = "egg: 4\nflour: 500 g\nsalt: 2 g\nwater: 1 cup\nwater: 2 l\n"
    assert run("buy", text) == (bought, 0)


@pytest.mark.parametrize(
    "lines, bought",
    [
        # Sums are exact; only the result is rounded.
        (["a: 1/3", "a: 1/3", "a: 1/3"], ["a: 1"]),
        (["a: 0.004", "a: 0.004"], ["a: 0.01"]),
        # Amounts without a unit are summed apart from those with one.
        (["egg: 2 g", "egg: 1", "egg: 1 1/2", "egg: 3 g"], ["egg: 2.5", "egg: 5 g"]),
        # A name without an amount gives one line, or none beside a sum.
        (["Salt", "salt"], ["Salt"]),
        (["salt: 1", "salt"], ["salt: 1"]),
        # The first place gives the spelling, with or without an amount.
        (
            ["Olive  Oil", "olive oil: 1 l", "OLIVE OIL: 2 ml"],
            ["Olive Oil: 1 l"],
        ),
        (["EGG: 1", "egg: 1 g", "Egg"], ["EGG: 1", "EGG: 1 g"]),
        (["b", "C: 1", "a: 1"], ["a: 1", "b", "C: 1"]),
    ],
)
def test_buy(lines, bought):
    text = "".join(f"# {number}\n- {line}\n" for number, line in enumerate(lines))
    assert run("buy", text) == ("".join(f"{line}\n" for line in bought), 0)


@pytest.mark.parametrize("text", ["", "# Soup\n> Boil."])
def test_buy_without_ingredients(text):
    assert run("buy", text) == ("nothing\n", 0)
