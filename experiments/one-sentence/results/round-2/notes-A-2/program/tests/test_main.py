import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"
SOUP = "# Soup\n- water\n> Boil it.\n"
# One good call of each command, with its arguments separated by blanks.
COMMANDS = [
    "check",
    "titles",
    "show",
    "names",
    "buy",
    "stock",
    "scale 2",
    "time",
    "json",
    "tags",
    "tagged quick",
    "plan Soup=1",
]


def run_main(arguments, text=b""):
    return subprocess.run(
        [sys.executable, str(MAIN), *arguments], input=text, capture_output=True
    )


def assert_output(command, text, output, exit_code=0):
    result = run_main(command.split(), text.encode())
    assert result.stdout.decode() == output
    assert result.returncode == exit_code


@pytest.mark.parametrize("text", ["", " \t\n\n", SOUP, "#Soup\n-water\n>Boil."])
def test_check_accepts_good_texts(text):
    assert_output("check", text, "ok\n")


@pytest.mark.parametrize("text", ["", "\n \t \n"])
def test_titles_without_recipes(text):
    assert_output("titles", text, "nothing\n")


def test_titles_in_text_order():
    text = SOUP + "\n \t#\t Bread  and  butter \t\n# Apple pie"
    assert_output("titles", text, "Soup\nBread and butter\nApple pie\n")


def test_titles_keeps_non_ascii_text():
    assert_output("titles", "# Crème brûlée\n", "Crème brûlée\n")


def test_titles_passes_other_bytes_through():
    assert run_main(["titles"], b"# \xff\n").stdout == b"\xff\n"


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize(
    "text, error",
    [
        ("Soup", "line 1: unknown line"),
        ("# Soup\n\n \nwater", "line 4: unknown line"),
        ("#", "line 1: missing text"),
        ("# Soup\n - \t", "line 2: missing text"),
        ("# Soup\n>", "line 2: missing text"),
        ("-", "line 1: missing text"),
        ("- water", "line 1: no recipe yet"),
        ("\n> Boil it.\n# Soup", "line 2: no recipe yet"),
        ("# Soup\nbad\n- salt", "line 2: unknown line"),
        ("# Soup\n\f\n", "line 2: unknown line"),
        ("# A\u2028B\nbad", "line 2: unknown line"),
    ],
)
def test_first_wrong_line(command, text, error):
    assert_output(command, text, error + "\n", 1)


@pytest.mark.parametrize("text", [b"", SOUP.encode(), b"bad"])
@pytest.mark.parametrize(
    "arguments, message",
    [
        ([], "missing command"),
        ([""], "unknown command "),
        (["bake"], "unknown command bake"),
        (["bake", "a", "b"], "unknown command bake"),
        (["Check"], "unknown command Check"),
        *(
            ([*command.split(), "x"], "too many arguments")
            for command in COMMANDS
            if command != "buy" and not command.startswith("plan")
        ),
    ],
)
def test_wrong_call(arguments, message, text):
    result = run_main(arguments, text)
    assert result.returncode == 2
    assert result.stdout == b""
    assert result.stderr.decode() == f"usage: {message}\n"


def test_unknown_command_passes_other_bytes_through():
    result = run_main([b"\xff"])
    assert result.stderr == b"usage: unknown command \xff\n"


@pytest.mark.parametrize(
    "line, shown",
    [
        ("- salt", "- salt"),
        ("-egg:3", "- egg: 3"),
        ("- flour: 200 g", "- flour: 200 g"),
        (" \t-\t brown  sugar \t:\t 10 \t tbsp \t", "- brown sugar: 10 tbsp"),
        ("- water: 1" + "0" * 5000, "- water: 1" + "0" * 5000),
    ],
)
def test_show_ingredient_forms(line, shown):
    assert_output("show", f"# Soup\n{line}\n", f"# Soup\n{shown}\n")


@pytest.mark.parametrize(
    "written, shown",
    [
        ("0.5 l", "0.5 l"),
        ("1/2 cup", "0.5 cup"),
        ("1 1/2 cup", "1.5 cup"),
        ("1 \t 1/2\tcup", "1.5 cup"),
        ("3/2", "1.5"),
        ("1 3/2", "2.5"),
        ("4/2", "2"),
        ("2.50", "2.5"),
        ("2.00", "2"),
        ("100.0", "100"),
        ("10.05", "10.05"),
        ("1/3", "0.33"),
        ("2/3", "0.67"),
        ("1/8", "0.13"),
        ("1.005", "1.01"),
        ("1.00499999999999999999999999", "1"),
        ("0.995", "1"),
        ("0.005", "0.01"),
        ("0.0049", "0.01"),
        ("1/1000", "0.01"),
        ("12345678901234567890.125", "12345678901234567890.13"),
        ("1" + "0" * 5000 + ".5", "1" + "0" * 5000 + ".5"),
        ("1/1" + "0" * 5000, "0.01"),
    ],
)
def test_show_prints_amounts_as_rounded_decimals(written, shown):
    text = f"# Soup\n- milk: {written}\n"
    assert_output("show", text, f"# Soup\n- milk: {shown}\n")


def test_show_tidies_recipes_in_text_order():
    text = (
        "\n#Soup\n>Boil  it: 5 min.\n-water:2 l\n> Serve.\n-salt\n\n\n"
        "  #  Tea: green\n# Stew\n>Wait."
    )
    output = (
        "# Soup\n- water: 2 l\n- salt\n> Boil  it: 5 min.\n> Serve.\n\n"
        "# Tea: green\n\n# Stew\n> Wait.\n"
    )
    assert_output("show", text, output)


@pytest.mark.parametrize("text", ["", "\n \t \n"])
def test_show_without_recipes(text):
    assert_output("show", text, "nothing\n")


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize(
    "line, message",
    [
        ("- :", "missing name"),
        ("- : 3", "missing name"),
        ("- \t: 0g", "missing name"),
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
        ("- egg: 1.", "bad amount"),
        ("- egg: 1,5", "bad amount"),
        ("- egg: 1.2.3", "bad amount"),
        ("- egg: 0/2", "bad amount"),
        ("- egg: 1/0", "bad amount"),
        ("- egg: 01/2", "bad amount"),
        ("- egg: 1/02", "bad amount"),
        ("- egg: 1 /2", "bad amount"),
        ("- egg: 1/ 2", "bad amount"),
        ("- egg: 1/2/3", "bad amount"),
        ("- egg: 1.5/2", "bad amount"),
        ("- egg: 1/2.5", "bad amount"),
        ("- egg: 0 1/2", "bad amount"),
        ("- egg: 01 1/2", "bad amount"),
        ("- egg: 1 2", "bad amount"),
        ("- egg: 1 0.5", "bad amount"),
        ("- egg: 1.5 1/2", "bad amount"),
        ("- egg: 1-1/2", "bad amount"),
        ("- egg: 1 1 1/2", "bad amount"),
        ("- egg: 1/2cup", "bad amount"),
        ("- egg: \u00bd", "bad amount"),
        ("- egg: \u0663", "bad amount"),
        ("- egg: three", "bad amount"),
        ("- flour: 200 G", "bad amount"),
        ("- flour: 200 g2", "bad amount"),
        ("- flour: 200 \u00e4", "bad amount"),
        ("- flour: 200 g flat", "bad amount"),
        ("- a: b: 1", "bad amount"),
        ("- egg: 1:", "bad amount"),
    ],
)
def test_wrong_ingredient(command, line, message):
    assert_output(command, f"# Soup\n{line}\n- salt\n", f"line 2: {message}\n", 1)


@pytest.mark.parametrize("line", ["- : 3", "- egg: 0"])
def test_no_recipe_yet_goes_before_ingredient_messages(line):
    assert_output("check", line, "line 1: no recipe yet\n", 1)


def test_steps_are_not_read_as_ingredients():
    assert_output("check", "# Soup\n> : 0\n", "ok\n")


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize(
    "first, second",
    [
        ("Soup", "Soup"),
        ("Olive Oil", "olive oil"),
        ("olive oil", " \tOLIVE \t  OIL\t "),
        ("Crème brûlée", "CRÈME BRÛLÉE"),
    ],
)
def test_duplicate_title(command, first, second):
    text = f"# {first}\n- salt\n# Bread\n#{second}\n> Boil.\n"
    assert_output(command, text, "line 4: duplicate title\n", 1)


def test_wrong_line_before_duplicate_title_goes_first():
    assert_output("show", "# Soup\nbad\n# soup\n", "line 2: unknown line\n", 1)


@pytest.mark.parametrize(
    "first, second",
    [
        ("Maß", "MASS"),
        ("Olive oil", "Oliveoil"),
        ("Olive oil", "Olive\u00a0oil"),
        ("Crème", "Creme"),
    ],
)
def test_different_titles(first, second):
    text = f"# {first}\n# {second}\n"
    assert_output("titles", text, f"{first}\n{second}\n")


def test_show_keeps_repeated_ingredients_as_written():
    text = "#  Olive \t Bread\n- Olive  Oil: 1 l\n- olive\toil \t: 2 l\n"
    output = "# Olive Bread\n- Olive Oil: 1 l\n- olive oil: 2 l\n"
    assert_output("show", text, output)


@pytest.mark.parametrize("text", ["", "\n \t \n", "# Soup\n> Boil.\n# Bread\n"])
def test_names_without_ingredients(text):
    assert_output("names", text, "nothing\n")


def test_names_prints_each_name_once_as_first_written():
    text = (
        "# Soup\n- Water: 1 l\n-  Olive \t Oil\n- salt\n"
        "# Bread\n- olive oil: 2 tbsp\n- WATER: 200 ml\n- water\n"
    )
    assert_output("names", text, "Olive Oil\nsalt\nWater\n")


def test_names_sorts_in_small_letters_by_unicode_number():
    text = "# A\n- \u00c4pfel\n- zucchini\n- eggs\n- Egg yolk\n# B\n- Zimt\n- egg\n"
    output = "egg\nEgg yolk\neggs\nZimt\nzucchini\n\u00c4pfel\n"
    assert_output("names", text, output)


@pytest.mark.parametrize("text", ["", "\n \t \n", "# Soup\n> Boil.\n# Bread\n"])
def test_buy_without_ingredients(text):
    assert_output("buy", text, "nothing\n")


def test_buy_gathers_all_recipes():
    text = (
        "# Soup\n- water: 2 l\n- salt\n- egg: 1\n"
        "# Cake\n- flour: 1/2 kg\n- egg: 3\n- water: 1 cup\n- salt: 2 g\n"
    )
    output = "egg: 4\nflour: 500 g\nsalt: 2 g\nwater: 1 cup\nwater: 2 l\n"
    assert_output("buy", text, output)


@pytest.mark.parametrize(
    "amounts, total",
    [
        (["1/3", "1/3", "1/3"], "1"),
        (["0.004", "0.004"], "0.01"),
        (["1 1/2 l", "0.25 l"], "1.75 l"),
    ],
)
def test_buy_adds_exact_amounts(amounts, total):
    text = "# Soup\n" + "".join(f"- milk: {amount}\n" for amount in amounts)
    assert_output("buy", text, f"milk: {total}\n")


@pytest.mark.parametrize(
    "line", ["serves: 4", "serves:4", " \t serves \t : \t 4 \t "]
)
def test_show_prints_information_below_the_title(line):
    text = f"# Soup\n\n{line}\n- water: 2 l\n> Boil.\n"
    assert_output("show", text, "# Soup\nserves: 4\n- water: 2 l\n> Boil.\n")


def test_each_recipe_has_its_own_information():
    text = "# A\n- salt\n# B\nserves: 1\n# C\n> Wait.\n# D\nserves: 1" + "0" * 5000
    output = (
        "# A\n- salt\n\n# B\nserves: 1\n\n# C\n> Wait.\n\n"
        "# D\nserves: 1" + "0" * 5000 + "\n"
    )
    assert_output("show", text, output)


@pytest.mark.parametrize(
    "command, output",
    [
        ("check", "ok\n"),
        ("titles", "Soup\n"),
        ("names", "salt\n"),
        ("buy", "salt\n"),
    ],
)
def test_other_commands_accept_information(command, output):
    assert_output(command, "# Soup\nserves: 4\n- salt\n", output)


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize(
    "text, error",
    [
        ("serves: 4", "line 1: no recipe yet"),
        ("serves: x", "line 1: no recipe yet"),
        ("# Soup\n- salt\nserves: 4", "line 3: too late"),
        ("# Soup\n> Boil.\nserves: 4", "line 3: too late"),
        ("# Soup\nserves: 4\n- salt\nserves: x", "line 4: too late"),
        ("# Soup\nserves: 4\nserves: 4", "line 3: given twice"),
        ("# Soup\nserves: 4\nserves:", "line 3: given twice"),
        ("# Soup\nserves:", "line 2: bad value"),
        ("# Soup\nserves: \t", "line 2: bad value"),
        ("# Soup\nserves: 0", "line 2: bad value"),
        ("# Soup\nserves: 04", "line 2: bad value"),
        ("# Soup\nserves: -1", "line 2: bad value"),
        ("# Soup\nserves: 1.5", "line 2: bad value"),
        ("# Soup\nserves: 1/2", "line 2: bad value"),
        ("# Soup\nserves: 4 people", "line 2: bad value"),
        ("# Soup\nserves: 4: 5", "line 2: bad value"),
        ("# Soup\nserves: \u0663", "line 2: bad value"),
        ("# Soup\nserves 4", "line 2: unknown line"),
        ("# Soup\n: 4", "line 2: unknown line"),
        ("# Soup\nServes: 4", "line 2: unknown line"),
        ("# Soup\ncost: 4", "line 2: unknown line"),
        ("cost: 4", "line 1: unknown line"),
        ("# Soup\n- salt\ncost: 4", "line 3: unknown line"),
        ("time: 4 min", "line 1: no recipe yet"),
        ("time: x", "line 1: no recipe yet"),
        ("# Soup\n- salt\ntime: 4 min", "line 3: too late"),
        ("# Soup\n> Boil.\ntime: x", "line 3: too late"),
        ("# Soup\ntime: 4 min\ntime: x", "line 3: given twice"),
        ("# Soup\nTime: 4 min", "line 2: unknown line"),
    ],
)
def test_wrong_information(command, text, error):
    assert_output(command, text, error + "\n", 1)
