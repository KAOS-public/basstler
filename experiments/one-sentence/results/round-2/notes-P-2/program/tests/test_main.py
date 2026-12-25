import importlib
import json
import os
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"
EVERY = pytest.mark.parametrize(
    "command",
    [
        *("check", "titles", "show", "names", "buy", "time", "json"),
        *("tags", "stock"),
    ],
)


def start(arguments, source=b""):
    return subprocess.run(
        [sys.executable, str(MAIN), *arguments],
        input=source,
        capture_output=True,
    )


def run(source, *arguments):
    result = start(arguments, source.encode())
    return result.stdout.decode(), result.returncode


def test_check_accepts_recipes():
    assert run("# Soup\n- water\n> Boil it.\n", "check") == ("ok\n", 0)


def test_titles_are_printed_in_text_order():
    source = "# Soup\n- water\n# Bread\n> Bake.\n# Stew\n"
    assert run(source, "titles") == ("Soup\nBread\nStew\n", 0)


@pytest.mark.parametrize("source", ["", "\n", " \t \n\n\t"])
def test_text_without_recipes(source):
    assert run(source, "check") == ("ok\n", 0)
    assert run(source, "titles") == ("nothing\n", 0)


@pytest.mark.parametrize(
    "source",
    ["#Soup", " \t# \t Soup \t \n", "\n\n  #\tSoup\n\t-water\n  >  Boil."],
)
def test_blanks_do_not_count(source):
    assert run(source, "titles") == ("Soup\n", 0)


@pytest.mark.parametrize(
    "title", ["Pea and ham", "# 2", "Crème brûlée", "a\rb", "a\x0cb\u2028c"]
)
def test_title_text_is_kept(title):
    assert run(f"# {title}\n", "titles") == (f"{title}\n", 0)


@EVERY
@pytest.mark.parametrize(
    "source, message",
    [
        ("water", "line 1: unknown line"),
        ("# Soup\n\n \t\nwater\n", "line 4: unknown line"),
        ("\x0c\n", "line 1: unknown line"),
        ("\ufeff# Soup\n", "line 1: unknown line"),
        ("#", "line 1: missing text"),
        ("# Soup\n - \t\n", "line 2: missing text"),
        ("# Soup\n>\n", "line 2: missing text"),
        ("-", "line 1: missing text"),
        (">", "line 1: missing text"),
        ("- water", "line 1: no recipe yet"),
        ("\n> Boil.\n# Soup\n", "line 2: no recipe yet"),
    ],
)
def test_first_wrong_line_is_reported(command, source, message):
    assert run(source, command) == (f"{message}\n", 1)


@pytest.mark.parametrize(
    "source, reports",
    [
        ("# Soup\noops\n-\n", ["2: unknown line", "3: missing text"]),
        ("- water\noops\n", ["1: no recipe yet", "2: unknown line"]),
        (
            "# Soup\n- a: 0\n\n- b\n> \nwhat\n",
            ["2: bad amount", "5: missing text", "6: unknown line"],
        ),
        # A line with several faults gets only its first message.
        ("- : 0\n-\n", ["1: no recipe yet", "2: missing text"]),
        ("# S\n- x\nserves: 0\n- : 0", ["3: too late", "4: missing name"]),
        # A wrong title line starts a new recipe, also as the first one.
        ("#\nserves: 1\n- a\n> b", ["1: missing text"]),
        ("# A\n- x\n#\nserves: 1", ["3: missing text"]),
        ("# A\nserves: 1\n# a\nserves: 2", ["3: duplicate title"]),
        ("# A\n# A\n# A", ["2: duplicate title", "3: duplicate title"]),
        ("#\n#", ["1: missing text", "2: missing text"]),
        # A wrong ingredient or step makes information come too late.
        ("# S\n-\nserves: 1", ["2: missing text", "3: too late"]),
        ("# S\n>\ntime: 0", ["2: missing text", "3: too late"]),
        ("# S\n- : 1\ntags: a", ["2: missing name", "3: too late"]),
        ("# S\n- a: 0\ntags: a", ["2: bad amount", "3: too late"]),
        # Without a recipe there is nothing that it could stand in.
        ("- a\n# S\nserves: 1", ["1: no recipe yet"]),
        ("serves: 1\n# S\nserves: 1", ["1: no recipe yet"]),
        # A key with a bad value has been given.
        (
            "# S\nserves: 0\nserves: 1\nserves: 0",
            ["2: bad value", "3: given twice", "4: given twice"],
        ),
        ("# S\ntime: x\nserves: 1\ntags: a", ["2: bad value"]),
        ("# S\nserves\nserves: 1", ["2: unknown line"]),
    ],
)
def test_check_reports_every_wrong_line(source, reports):
    printed = "".join(f"line {report}\n" for report in reports)
    assert run(source, "check") == (printed, 1)
    first = f"line {reports[0]}\n"
    assert run(source, "titles") == (first, 1)


def test_check_reports_every_wrong_line_with_only():
    source = "# Soup\noops\n# Bread\n-\n"
    printed = "line 2: unknown line\nline 4: missing text\n"
    for title in ["Soup", "Stew"]:
        assert run(source, "check", "--only", title) == (printed, 1)


@pytest.mark.parametrize(
    "arguments, message",
    [
        ([], "missing command"),
        (["bake"], "unknown command bake"),
        (["Check"], "unknown command Check"),
        ([""], "unknown command "),
        (["bake", "more"], "unknown command bake"),
        (["check", "titles"], "too many arguments"),
        (["titles", ""], "too many arguments"),
        (["show", "a", "b"], "too many arguments"),
        (["names", "salt"], "too many arguments"),
        (["buy", "salt"], "bad argument"),
        (["buy", ""], "bad argument"),
        (["buy", "--All"], "bad argument"),
        (["buy", "--all "], "bad argument"),
        (["buy", "--all", "--all"], "too many arguments"),
        (["buy", "salt", "--all"], "too many arguments"),
        (["show", "--all"], "too many arguments"),
        (["time", "salt"], "too many arguments"),
        (["json", "salt"], "too many arguments"),
        (["scale"], "missing argument"),
        (["scale", "2", "3"], "too many arguments"),
        (["scale", "x", "3"], "too many arguments"),
        *(
            (["scale", value], "bad servings")
            for value in [
                *("", "0", "04", " 4", "4 ", "4\n", "\t4", "-1", "+1"),
                *("1.5", "1/2", "1_000", "1e3", "four", "\u0664", "\u00b2"),
                os.fsdecode(b"\xff"),
            ]
        ),
    ],
)
@pytest.mark.parametrize("source", ["", "# Soup\n", "water\n"])
def test_wrong_call(source, arguments, message):
    result = start(arguments, source.encode())
    assert result.returncode == 2
    assert result.stdout == b""
    assert result.stderr == f"usage: {message}\n".encode()


def test_unknown_command_keeps_its_bytes():
    name = b"b\xc3\xa4ke\xff"
    result = start([os.fsdecode(name)])
    assert result.stderr == b"usage: unknown command " + name + b"\n"


@pytest.fixture
def program(monkeypatch):
    """The program as a module, to try commands that do not exist yet."""
    monkeypatch.syspath_prepend(str(MAIN.parent))
    return importlib.import_module("main")


def add_command(program, monkeypatch, source):
    """Add a command "find <word> <word>" that finds nothing in the source."""

    def read_word(argument):
        if not argument.isalpha():
            raise program.UsageError(f"bad word {argument}")
        return argument

    def find(recipes, first, second):
        raise program.CannotError(f"find {first} {second}")

    command = program.Command(find, (read_word, read_word))
    monkeypatch.setitem(program.COMMANDS, "find", command)
    monkeypatch.setattr(program, "read_input", lambda: source)


@pytest.mark.parametrize(
    "arguments, source, message, exit_code",
    [
        (["find"], "water", "usage: missing argument", 2),
        (["find", "1"], "water", "usage: missing argument", 2),
        (["find", "1", "b", "c"], "water", "usage: too many arguments", 2),
        (["find", "1", "2"], "water", "usage: bad word 1", 2),
        (["find", "a", "2"], "water", "usage: bad word 2", 2),
        (["find", "a", "b"], "water", "line 1: unknown line", 1),
        (["find", "a", "b"], "# Soup", "cannot: find a b", 3),
    ],
)
def test_errors_of_commands_to_come(
    program, monkeypatch, capfd, arguments, source, message, exit_code
):
    add_command(program, monkeypatch, source)
    assert program.main(arguments) == exit_code
    output, errors = capfd.readouterr()
    assert (errors if exit_code == 2 else output) == f"{message}\n"
    assert (output if exit_code == 2 else errors) == ""


@pytest.mark.parametrize(
    "line, shown",
    [
        ("- salt", "- salt"),
        ("-salt", "- salt"),
        ("- egg: 3", "- egg: 3"),
        ("- flour: 200 g", "- flour: 200 g"),
        (" \t-\t flour \t:\t 200 \t g \t", "- flour: 200 g"),
        ("- egg:3", "- egg: 3"),
        ("- water: 10 l", "- water: 10 l"),
        ("- Olive \t Oil", "- Olive Oil"),
        ("- # 2 > - x: 1", "- # 2 > - x: 1"),
        ("- rice: " + "9" * 5000, "- rice: " + "9" * 5000),
    ],
)
def test_show_ingredient_forms(line, shown):
    assert run(f"# Soup\n{line}\n", "show") == (f"# Soup\n{shown}\n", 0)


def test_show_groups_and_separates_recipes():
    source = (
        "\n#Soup\n>  Boil  it.\n- water:  2  l\n\n>Serve: hot\n- salt\n"
        "#\tBread\n\n\n# Stew\n> Bake.\n"
    )
    shown = (
        "# Soup\n- water: 2 l\n- salt\n> Boil  it.\n> Serve: hot\n"
        "\n# Bread\n"
        "\n# Stew\n> Bake.\n"
    )
    assert run(source, "show") == (shown, 0)
    assert run(shown, "show") == (shown, 0)


@pytest.mark.parametrize("source", ["", " \t \n\n"])
def test_show_without_recipes(source):
    assert run(source, "show") == ("nothing\n", 0)


@EVERY
@pytest.mark.parametrize("text", [":", ": 3", " \t: 200 g", ":bad", "::"])
def test_missing_name(command, text):
    source = f"# Soup\n- {text}\n"
    assert run(source, command) == ("line 2: missing name\n", 1)


@EVERY
@pytest.mark.parametrize(
    "amount",
    [
        "",
        " \t",
        " 200g",
        " 0",
        " 0 g",
        " 03",
        " -1",
        " +1",
        " 1,5 l",
        " 0.0",
        " 0.000 l",
        " 00.5",
        " 01.5",
        " .5",
        " 5.",
        " 1.2.3",
        " -0.5",
        " 1e3",
        " 1_000",
        " 0.5l",
        " 0/2",
        " 1/0",
        " 01/2",
        " 1/02",
        " 1 /2",
        " 1/ 2",
        " 1 / 2",
        " 1//2",
        " 1/2/3",
        " 1/",
        " /2",
        " 1.5/2",
        " 1/2.5",
        " 0 1/2",
        " 01 1/2",
        " 1.5 1/2",
        " 1 0.5",
        " 1/2 1/2",
        " 1 1 1/2",
        " 1/2cup",
        " \u00bd",
        " g",
        " two",
        " 2 L",
        " 2 Kg",
        " 2 m2",
        " 2 \u00e9",
        " 2 g.",
        " 2 table spoons",
        " 2 3",
        " \u0663",
        " \uff13",
        " 2\u00a0g",
        " 3\r",
        ": 3",
        " 3 :",
    ],
)
def test_bad_amount(command, amount):
    source = f"# Soup\n- flour:{amount}\n"
    assert run(source, command) == ("line 2: bad amount\n", 1)


@pytest.mark.parametrize(
    "source, message",
    [
        ("- :", "line 1: no recipe yet"),
        ("- egg: 0", "line 1: no recipe yet"),
        ("# Soup\n- : 0\n", "line 2: missing name"),
        ("# Soup\n- egg: 0\nwater\n", "line 2: bad amount"),
        ("# Soup\nwater\n- egg: 0\n", "line 2: unknown line"),
    ],
)
def test_order_of_messages(source, message):
    assert run(source, "show") == (f"{message}\n", 1)


def test_colons_mean_nothing_in_titles_and_steps():
    assert run("# :\n> : 0\n", "show") == ("# :\n> : 0\n", 0)


@pytest.mark.parametrize(
    "written, printed",
    [
        ("0.5 l", "0.5 l"),
        ("1/2 cup", "0.5 cup"),
        ("1 1/2 cup", "1.5 cup"),
        (" \t1 \t 1/2\tcup", "1.5 cup"),
        ("3/2", "1.5"),
        ("1 3/2", "2.5"),
        ("4/2", "2"),
        ("2.50", "2.5"),
        ("2.00 g", "2 g"),
        ("10.0", "10"),
        ("100", "100"),
        ("1.05", "1.05"),
        ("1/3", "0.33"),
        ("2/3", "0.67"),
        ("1/8", "0.13"),
        ("0.125", "0.13"),
        ("2.675", "2.68"),
        ("0.1249999999999999999999999", "0.12"),
        ("1.995", "2"),
        ("0.005", "0.01"),
        ("0.001 g", "0.01 g"),
        ("1/1000", "0.01"),
        ("0.015", "0.02"),
        ("12345678901234567890.125", "12345678901234567890.13"),
        ("9" * 5000 + ".5", "9" * 5000 + ".5"),
        ("9" * 5000 + ".999", "1" + "0" * 5000),
        ("1/" + "9" * 5000, "0.01"),
        ("9" * 5000 + " 1/2", "9" * 5000 + ".5"),
    ],
)
def test_show_prints_amounts_rounded(written, printed):
    source = f"# Soup\n- milk: {written}\n"
    assert run(source, "show") == (f"# Soup\n- milk: {printed}\n", 0)


def test_amounts_are_kept_exactly(program):
    source = "# Soup\n- a: 1/3\n- b: 0.001\n- c: 1 1/2\n"
    ingredients = program.parse_recipes(source)[0].ingredients
    amounts = [ingredient.amount for ingredient in ingredients]
    assert amounts == [Fraction(1, 3), Fraction(1, 1000), Fraction(3, 2)]


@pytest.mark.parametrize(
    "name, printed",
    [
        ("Pea  and\tham", "Pea and ham"),
        (" \tOLIVE \t \t oil\t ", "OLIVE oil"),
        ("a\u00a0 \u00a0b", "a\u00a0 \u00a0b"),
        ("a\x0c\x0cb", "a\x0c\x0cb"),
    ],
)
def test_names_are_printed_with_single_spaces(name, printed):
    source = f"# {name}\n- {name} : 2 g\n"
    assert run(source, "titles") == (f"{printed}\n", 0)
    assert run(source, "show") == (f"# {printed}\n- {printed}: 2 g\n", 0)


def test_steps_are_not_names():
    source = "# Soup\n> Boil \t it.\n> boil it.\n"
    assert run(source, "show") == (source, 0)


SAME_NAMES = [
    ("olive oil", "Olive  Oil"),
    ("olive oil", "\tOLIVE\t \tOIL "),
    ("Crème brûlée", "CRÈME BRÛLÉE"),
    ("straße", "STRAẞE"),
    ("οδός", "ΟΔΌΣ"),
]
OTHER_NAMES = [
    ("olive oil", "oliveoil"),
    ("straße", "STRASSE"),
    ("Creme", "Crème"),
    ("a b", "a\u00a0b"),
    ("soup", "soup."),
]


@EVERY
@pytest.mark.parametrize("first, second", SAME_NAMES)
def test_two_recipes_may_not_have_the_same_title(command, first, second):
    source = f"# {first}\n- salt\n# Bread\n# {second}\n"
    assert run(source, command) == ("line 4: duplicate title\n", 1)


@pytest.mark.parametrize("first, second", OTHER_NAMES)
def test_titles_that_differ(first, second):
    source = f"# {first}\n# {second}\n"
    assert run(source, "check") == ("ok\n", 0)


@pytest.mark.parametrize(
    "source, report",
    [
        ("# a\n# A\n# a\n", "line 2: duplicate title"),
        ("# a\n# A\nwater\n", "line 2: duplicate title"),
        ("# a\nwater\n# A\n", "line 2: unknown line"),
        ("# a\n- x: 0\n# A\n", "line 2: bad amount"),
    ],
)
def test_duplicate_title_in_order_of_messages(source, report):
    assert run(source, "titles") == (f"{report}\n", 1)


def test_an_ingredient_may_stand_several_times():
    source = "# Soup\n- Salt\n- salt: 1 g\n- SALT\n# Salt\n- soup\n"
    shown = "# Soup\n- Salt\n- salt: 1 g\n- SALT\n\n# Salt\n- soup\n"
    assert run(source, "show") == (shown, 0)


@pytest.mark.parametrize(
    "names, same",
    [(pair, True) for pair in SAME_NAMES]
    + [(pair, False) for pair in OTHER_NAMES],
)
def test_name_keys(program, names, same):
    first, second = map(importlib.import_module("names").name_key, names)
    assert (first == second) is same


def test_names_prints_every_ingredient_once():
    source = (
        "# Soup\n- water: 1 l\n- salt\n> Add pepper.\n"
        "# Bread\n- flour: 2 kg\n- Salt: 1 g\n- water: 2 cup\n"
    )
    assert run(source, "names") == ("flour\nsalt\nwater\n", 0)


@pytest.mark.parametrize("first, second", SAME_NAMES)
def test_names_prints_the_first_spelling_of_a_name(first, second):
    source = f"# A\n- {first}\n# B\n- {second}: 2 g\n"
    printed = " ".join(first.split())
    assert run(source, "names") == (f"{printed}\n", 0)


@pytest.mark.parametrize(
    "ordered",
    [
        ["apple", "Banana", "cherry"],
        ["egg", "egg white", "eggs"],
        ["a b", "a!", "ab"],
        ["_x", "Ax", "bx"],
        ["zucchini", "Äpfel", "öl"],
        ["f", "\uff41", "\U00010428"],
    ],
)
def test_names_are_sorted_in_small_letters_by_unicode_number(ordered):
    lines = "".join(f"- {name}\n" for name in reversed(ordered))
    printed = "".join(f"{name}\n" for name in ordered)
    assert run(f"# Soup\n{lines}", "names") == (printed, 0)


@pytest.mark.parametrize("source", ["", " \n", "# Soup\n> Boil.\n# Bread\n"])
def test_names_without_ingredients(source):
    assert run(source, "names") == ("nothing\n", 0)


def test_empty_list_of_a_command_to_come(program, monkeypatch, capfd):
    command = program.Command(lambda recipes: [])
    monkeypatch.setitem(program.COMMANDS, "none", command)
    monkeypatch.setattr(program, "read_input", lambda: "# Soup\n")
    assert program.main(["none"]) == 0
    assert capfd.readouterr() == ("nothing\n", "")


def test_buy_the_example():
    source = (
        "# Soup\n- water: 2 l\n- salt\n- egg: 1\n"
        "# Cake\n- flour: 1/2 kg\n- egg: 3\n- water: 1 cup\n- salt: 2 g\n"
    )
    printed = "egg: 4\nflour: 500 g\nsalt: 2 g\nwater: 1 cup\nwater: 2 l\n"
    assert run(source, "buy") == (printed, 0)


@pytest.mark.parametrize(
    "lines, printed",
    [
        (["a: 1 g", "a: 2 g", "a: 1/2 g"], ["a: 3.5 g"]),
        (["a: 1", "a: 2"], ["a: 3"]),
        (["a: 2 g", "a: 1", "a: 3 cup"], ["a: 1", "a: 3 cup", "a: 2 g"]),
        (["a: 1 g", "a: 1 gram"], ["a: 1 g", "a: 1 gram"]),
        (["a", "a"], ["a"]),
        (["a", "a: 1", "a"], ["a: 1"]),
        (["a: 1/3", "a: 1/3", "a: 1/3"], ["a: 1"]),
        (["a: 0.004", "a: 0.004"], ["a: 0.01"]),
        (["a: 0.001"], ["a: 0.01"]),
        (["eggs", "egg white: 1", "Egg"], ["Egg", "egg white: 1", "eggs"]),
    ],
)
def test_buy_adds_up(lines, printed):
    source = "# Soup\n" + "".join(f"- {line}\n" for line in lines)
    expected = "".join(f"{line}\n" for line in printed)
    assert run(source, "buy") == (expected, 0)


@pytest.mark.parametrize(
    "lines, printed",
    [
        (["a: 1 kg", "a: 250 g"], ["a: 1.25 kg"]),
        (["a: 1 l", "a: 250 ml"], ["a: 1.25 l"]),
        (["a: 1500 g"], ["a: 1.5 kg"]),
        (["a: 1500 ml"], ["a: 1.5 l"]),
        (["a: 0.5 kg"], ["a: 500 g"]),
        (["a: 0.5 l"], ["a: 500 ml"]),
        (["a: 999 g"], ["a: 999 g"]),
        (["a: 1000 g"], ["a: 1 kg"]),
        (["a: 1000 ml"], ["a: 1 l"]),
        (["a: 500 g", "a: 1/2 kg"], ["a: 1 kg"]),
        # The exact sum decides the unit, before it is rounded.
        (["a: 999.999 g"], ["a: 1000 g"]),
        (["a: 999999/1000000 l"], ["a: 1000 ml"]),
        (["a: 1005 g"], ["a: 1.01 kg"]),
        (["a: 1/3 kg", "a: 2/3 kg"], ["a: 1 kg"]),
        (["a: 0.000001 kg"], ["a: 0.01 g"]),
        (["a: 1 kg", "a: 1 l"], ["a: 1 kg", "a: 1 l"]),
        (["a: 1 g", "a: 1 ml"], ["a: 1 g", "a: 1 ml"]),
        # Lines of one name are in the order of the printed units.
        (["a: 2000 g", "a: 1 jar"], ["a: 1 jar", "a: 2 kg"]),
        (["a: 1 kg", "a: 1 jar", "a"], ["a: 1 jar", "a: 1 kg"]),
        (["a: 0.1 kg", "a: 1 jar"], ["a: 100 g", "a: 1 jar"]),
        (["a: 2000 ml", "a: 1 m"], ["a: 2 l", "a: 1 m"]),
        (["a: 2 l", "a: 1 pot", "a: 3"], ["a: 3", "a: 2 l", "a: 1 pot"]),
    ],
)
def test_buy_joins_small_and_large_units(lines, printed):
    source = "# Soup\n" + "".join(f"- {line}\n" for line in lines)
    expected = "".join(f"{line}\n" for line in printed)
    assert run(source, "buy") == (expected, 0)


BREAD = (
    "# Bread\n- flour: 1 kg\n- flour: 250 g\n- milk: 1/4 l\n- oil: 2 spoon\n"
)


def test_buy_the_example_with_joined_units():
    printed = "flour: 1.25 kg\nmilk: 250 ml\noil: 2 spoon\n"
    assert run(BREAD, "buy") == (printed, 0)


def test_other_commands_keep_the_units_of_the_text():
    source = "# A\nserves: 1\n- x: 1500 g\n- y: 0.5 l\n"
    assert run(source, "show") == (source, 0)
    scaled = "# A\nserves: 2\n- x: 3000 g\n- y: 1 l\n"
    assert run(source, "scale", "2") == (scaled, 0)
    written = (
        '[{"title":"A","serves":1,"ingredients":['
        '{"name":"x","amount":1500,"unit":"g"},'
        '{"name":"y","amount":0.5,"unit":"l"}],"steps":[]}]\n'
    )
    assert run(source, "json") == (written, 0)


def test_buy_joins_units_across_recipes_and_leaves_optional_out():
    source = "# A\n- x: 600 g\n# B\n- X: 0.4 kg\n- x: 1 kg ?\n"
    assert run(source, "buy") == ("x: 1 kg\n", 0)
    assert run(source, "buy", "--all") == ("x: 2 kg\n", 0)
    assert run(source, "buy", "--only", "B") == ("X: 400 g\n", 0)


@pytest.mark.parametrize("first, second", SAME_NAMES)
@pytest.mark.parametrize(
    "amounts, ends",
    [
        (("", ": 2 g"), [": 2 g"]),
        ((": 2 g", ""), [": 2 g"]),
        ((": 2 l", ": 1 g"), [": 1 g", ": 2 l"]),
        (("", ""), [""]),
    ],
)
def test_buy_spells_all_lines_as_at_the_first_place(
    first, second, amounts, ends
):
    source = f"# A\n- {first}{amounts[0]}\n# B\n- {second}{amounts[1]}\n"
    name = " ".join(first.split())
    expected = "".join(f"{name}{end}\n" for end in ends)
    assert run(source, "buy") == (expected, 0)


@pytest.mark.parametrize("source", ["", " \n", "# Soup\n> Boil.\n# Bread\n"])
def test_buy_without_ingredients(source):
    assert run(source, "buy") == ("nothing\n", 0)


@pytest.mark.parametrize(
    "line",
    ["serves: 4", "serves:4", " \tserves \t:\t 4 \t", "serves :4"],
)
def test_show_information_below_the_title(line):
    source = f"# Soup\n\n{line}\n- water: 2 l\n"
    shown = "# Soup\nserves: 4\n- water: 2 l\n"
    assert run(source, "show") == (shown, 0)
    assert run(shown, "show") == (shown, 0)


@pytest.mark.parametrize("value", ["1", "10", "105", "9" * 5000])
def test_servings_are_whole_numbers_from_one(value):
    source = f"# Soup\nserves: {value}\n"
    assert run(source, "show") == (source, 0)


def test_every_recipe_has_its_own_information():
    source = "# A\nserves: 2\n> Boil.\n# B\nserves: 3\n# C\n"
    shown = "# A\nserves: 2\n> Boil.\n\n# B\nserves: 3\n\n# C\n"
    assert run(source, "show") == (shown, 0)


@pytest.mark.parametrize(
    "command, printed",
    [
        ("check", "ok\n"),
        ("titles", "Soup\n"),
        ("names", "salt\n"),
        ("buy", "salt\n"),
    ],
)
def test_information_changes_no_other_command(command, printed):
    assert run("# Soup\nserves: 4\n- salt\n", command) == (printed, 0)


@EVERY
@pytest.mark.parametrize(
    "value",
    [
        "",
        " \t",
        " 0",
        " 04",
        " -1",
        " +1",
        " 1.5",
        " 1/2",
        " 1 1/2",
        " four",
        " 4 people",
        " 4: 5",
        ": 4",
        " \u0663",
        " \uff14",
        " 4\r",
        " \u00a04",
    ],
)
def test_bad_value(command, value):
    source = f"# Soup\nserves:{value}\n"
    assert run(source, command) == ("line 2: bad value\n", 1)


@pytest.mark.parametrize(
    "line",
    [
        "serves",
        "serves 4",
        ":",
        ": 4",
        " \t: serves",
        "Serves: 4",
        "SERVES: 4",
        "serve: 4",
        "ser ves: 4",
        "serves\x0c: 4",
        "Time: 4 min",
        "times: 4 min",
    ],
)
@pytest.mark.parametrize(
    "before", ["", "# Soup\n", "# Soup\nserves: 1\n", "# Soup\n- salt\n"]
)
def test_lines_that_are_no_information(before, line):
    number = before.count("\n") + 1
    report = f"line {number}: unknown line\n"
    assert run(f"{before}{line}\n", "check") == (report, 1)


@EVERY
@pytest.mark.parametrize(
    "source, report",
    [
        ("serves: 4", "line 1: no recipe yet"),
        ("serves: 0\n# Soup", "line 1: no recipe yet"),
        ("# Soup\n- salt\nserves: 4", "line 3: too late"),
        ("# Soup\n> Boil.\nserves: 4", "line 3: too late"),
        ("# Soup\nserves: 4\n- salt\nserves: 0", "line 4: too late"),
        ("# Soup\n> Boil.\nserves:", "line 3: too late"),
        ("# Soup\nserves: 4\nserves: 4", "line 3: given twice"),
        ("# Soup\nserves: 4\nserves: 0", "line 3: given twice"),
    ],
)
def test_information_messages(command, source, report):
    assert run(source, command) == (f"{report}\n", 1)


@pytest.mark.parametrize("mark", ["-", ">"])
def test_marked_lines_are_no_information(mark):
    source = f"# serves: 0\n{mark} serves: 4\n"
    assert run(source, "show") == (source, 0)


def test_scale_the_example():
    source = "# Soup\nserves: 4\n- water: 1 l\n- salt\n"
    shown = "# Soup\nserves: 6\n- water: 1.5 l\n- salt\n"
    assert run(source, "scale", "6") == (shown, 0)


def test_scale_uses_the_servings_of_each_recipe():
    source = (
        "#  Pea   soup\nserves:2\n- water: 1 1/2 l\n- egg: 3\n> Boil 2 l.\n"
        "# Bread\nserves: 8\n- flour: 1000 g\n# Air\nserves: 1\n"
    )
    shown = (
        "# Pea soup\nserves: 4\n- water: 3 l\n- egg: 6\n> Boil 2 l.\n"
        "\n# Bread\nserves: 4\n- flour: 500 g\n"
        "\n# Air\nserves: 4\n"
    )
    assert run(source, "scale", "4") == (shown, 0)


@pytest.mark.parametrize(
    "serves, amount, servings, printed",
    [
        ("3", "1", "1", "0.33"),
        ("3", "2", "1", "0.67"),
        ("3", "1/3", "9", "1"),
        ("8", "1", "1", "0.13"),
        ("1000", "1", "1", "0.01"),
        ("1", "0.001", "1000", "1"),
        ("7", "7", "1" + "0" * 5000, "1" + "0" * 5000),
        ("1" + "0" * 5000, "1" + "0" * 5000, "2", "2"),
    ],
)
def test_scale_calculates_exactly(serves, amount, servings, printed):
    source = f"# A\nserves: {serves}\n- x: {amount}\n"
    shown = f"# A\nserves: {servings}\n- x: {printed}\n"
    assert run(source, "scale", servings) == (shown, 0)


def test_scale_without_recipes():
    assert run("", "scale", "2") == ("nothing\n", 0)


@pytest.mark.parametrize(
    "source, title",
    [
        ("# Soup", "Soup"),
        ("# A\nserves: 1\n# Pea \t soup\n- salt\n# B\n", "Pea soup"),
        ("# B\n# A\nserves: 1\n", "B"),
    ],
)
def test_scale_needs_every_serves_line(source, title):
    report = f"cannot: no serves in {title}\n"
    assert run(source, "scale", "2") == (report, 3)


def test_scale_reports_wrong_text_first():
    report = "line 2: unknown line\n"
    assert run("# Soup\noops\n", "scale", "2") == (report, 1)


@pytest.mark.parametrize(
    "written, printed",
    [
        ("1 min", "1 min"),
        ("59 min", "59 min"),
        ("60 min", "1 h"),
        ("90 min", "1 h 30 min"),
        ("120 min", "2 h"),
        ("2 h", "2 h"),
        ("1 h 5 min", "1 h 5 min"),
        ("1 h 60 min", "2 h"),
        ("1 h 135 min", "3 h 15 min"),
        ("48 h", "48 h"),
        ("1 \t h \t 5 \t\t min", "1 h 5 min"),
        pytest.param(
            "6" + "0" * 5000 + " min", "1" + "0" * 4999 + " h", id="long min"
        ),
        pytest.param("9" * 5000 + " h", "9" * 5000 + " h", id="long h"),
    ],
)
def test_times_are_printed_in_hours_and_minutes(written, printed):
    source = f"# Soup\ntime: {written}\n"
    assert run(source, "show") == (f"# Soup\ntime: {printed}\n", 0)
    assert run(source, "time") == (
        f"Soup: {printed}\ntotal: {printed}\n",
        0,
    )


@EVERY
@pytest.mark.parametrize(
    "value",
    [
        "",
        "5",
        "h",
        "min",
        "5min",
        "1h",
        "1 h5 min",
        "1 h 5min",
        "0 min",
        "0 h",
        "1 h 0 min",
        "0 h 5 min",
        "05 min",
        "01 h",
        "1 h 05 min",
        "1.5 h",
        "1/2 h",
        "-1 min",
        "5 min 1 h",
        "1 h 5",
        "1 h 2 h",
        "1 min 2 min",
        "5 mins",
        "5 m",
        "1 H",
        "5 MIN",
        "1 d",
        "1 h, 5 min",
        "1\u00a0h",
        "\u0663 min",
        "5 min\r",
    ],
)
def test_bad_time(command, value):
    source = f"# Soup\ntime: {value}\n"
    assert run(source, command) == ("line 2: bad value\n", 1)


@EVERY
@pytest.mark.parametrize(
    "source, report",
    [
        ("time: 5 min", "line 1: no recipe yet"),
        ("# Soup\n- salt\ntime: 5 min", "line 3: too late"),
        ("# Soup\n> Boil.\ntime: 0 min", "line 3: too late"),
        ("# Soup\ntime: 5 min\nserves: 1\ntime: 0", "line 4: given twice"),
    ],
)
def test_time_line_messages(command, source, report):
    assert run(source, command) == (f"{report}\n", 1)


def test_time_the_example():
    source = (
        "# Soup\ntime: 90 min\n# Bread\nserves: 2\n"
        "# Cake\ntime:45 min\n- egg: 3\n"
    )
    printed = "Soup: 1 h 30 min\nCake: 45 min\ntotal: 2 h 15 min\n"
    assert run(source, "time") == (printed, 0)


@pytest.mark.parametrize("source", ["", "# Soup\nserves: 2\n- salt\n"])
def test_time_without_times(source):
    assert run(source, "time") == ("nothing\n", 0)


def test_information_keeps_its_order_and_scaling_keeps_the_time():
    source = "# Soup\ntime: 90 min\nserves: 2\n- egg: 1\n"
    shown = "# Soup\ntime: 1 h 30 min\nserves: 4\n- egg: 2\n"
    assert run(source, "scale", "4") == (shown, 0)


def test_json_the_example():
    source = (
        "# Soup\nserves: 4\ntime: 90 min\n- water: 1.5 l\n- salt\n> Boil it."
    )
    printed = (
        '[{"title":"Soup","serves":4,"time":90,"ingredients":'
        '[{"name":"water","amount":1.5,"unit":"l"},{"name":"salt"}],'
        '"steps":["Boil it."]}]\n'
    )
    assert run(source, "json") == (printed, 0)


@pytest.mark.parametrize("source", ["", "\n", " \t \n\n"])
def test_json_without_recipes(source):
    assert run(source, "json") == ("[]\n", 0)


def test_json_leaves_out_what_is_not_given():
    source = "# A\n# B\ntime: 1 h 5 min\nserves: 2\n- egg: 3\n"
    printed = (
        '[{"title":"A","ingredients":[],"steps":[]},'
        '{"title":"B","serves":2,"time":65,'
        '"ingredients":[{"name":"egg","amount":3}],"steps":[]}]\n'
    )
    assert run(source, "json") == (printed, 0)


@pytest.mark.parametrize(
    "written, number",
    [
        ("1 1/2", "1.5"),
        ("2.00", "2"),
        ("1/3", "0.33"),
        ("0.001", "0.01"),
        ("12345678901234567890.125", "12345678901234567890.13"),
        ("9" * 5000, "9" * 5000),
    ],
)
def test_json_prints_amounts_like_show(written, number):
    output, exit_code = run(f"# A\n- x: {written}\n", "json")
    assert f'{{"name":"x","amount":{number}}}' in output
    assert exit_code == 0


@pytest.mark.parametrize(
    "text, written",
    [
        ('say "hi"', r"say \"hi\""),
        ("a\\b", r"a\\b"),
        ('\\"', r"\\\""),
        (r"a\t", r"a\\t"),
        ("Crème / brûlée", "Crème / brûlée"),
        ("a\rb\x0cc\x01d\u2028e", "a\rb\x0cc\x01d\u2028e"),
    ],
)
def test_json_strings(text, written):
    source = f"# {text}\n- {text}\n> {text}\n"
    printed = (
        f'[{{"title":"{written}","ingredients":[{{"name":"{written}"}}],'
        f'"steps":["{written}"]}}]\n'
    )
    result = start(["json"], source.encode())
    assert (result.stdout, result.returncode) == (printed.encode(), 0)


def test_json_tabs():
    # Tabs stay in steps, in names they become one space.
    output, _ = run("# a\tb\n> c\t\td\n", "json")
    assert output == (
        '[{"title":"a b","ingredients":[],"steps":["c\\t\\td"]}]\n'
    )
    assert json.loads(output)[0]["steps"] == ["c\t\td"]


def test_json_keeps_bytes_that_are_not_utf_8():
    result = start(["json"], b"# a\xffb\n")
    expected = b'[{"title":"a\xffb","ingredients":[],"steps":[]}]\n'
    assert (result.stdout, result.returncode) == (expected, 0)


TWO_RECIPES = (
    "# Bread\ntime: 2 h\n- Salt: 1 g\n- flour: 1 kg\n> Bake.\n"
    "# Pea  Soup\nserves: 2\ntime: 30 min\n- salt: 2 g\n- water: 1 l\n"
)
SOUP_SHOWN = (
    "# Pea Soup\nserves: 2\ntime: 30 min\n- salt: 2 g\n- water: 1 l\n"
)


@pytest.mark.parametrize(
    "arguments, printed",
    [
        (["check"], "ok\n"),
        (["titles"], "Pea Soup\n"),
        (["show"], SOUP_SHOWN),
        (["names"], "salt\nwater\n"),
        (["buy"], "salt: 2 g\nwater: 1 l\n"),
        (
            ["scale", "4"],
            "# Pea Soup\nserves: 4\ntime: 30 min\n- salt: 4 g\n"
            "- water: 2 l\n",
        ),
        (["time"], "Pea Soup: 30 min\ntotal: 30 min\n"),
        (
            ["json"],
            '[{"title":"Pea Soup","serves":2,"time":30,"ingredients":'
            '[{"name":"salt","amount":2,"unit":"g"},'
            '{"name":"water","amount":1,"unit":"l"}],"steps":[]}]\n',
        ),
    ],
)
def test_only_answers_for_one_recipe(arguments, printed):
    for place in range(len(arguments) + 1):
        call = [*arguments[:place], "--only", "pea soup", *arguments[place:]]
        assert run(TWO_RECIPES, *call) == (printed, 0)


@pytest.mark.parametrize("title", ["Pea Soup", " \tPEA \t soup "])
def test_only_compares_titles_like_names(title):
    assert run(TWO_RECIPES, "titles", "--only", title) == ("Pea Soup\n", 0)


@pytest.mark.parametrize("title", ["--only", "check", "-x"])
def test_only_takes_the_next_argument_as_the_title(title):
    source = f"# {title}\n# Other\n"
    assert run(source, "--only", title, "titles") == (f"{title}\n", 0)


@pytest.mark.parametrize("command", ["names", "buy", "time"])
def test_only_recipe_with_an_empty_answer(command):
    source = "# A\n# B\ntime: 1 h\n- salt\n"
    assert run(source, command, "--only", "A") == ("nothing\n", 0)


@EVERY
@pytest.mark.parametrize("source", ["", "# Soup\n", "# Pea soup\n"])
def test_only_needs_the_recipe(command, source):
    report = "cannot: no recipe Pea pie\n"
    assert run(source, command, "--only", " Pea \t pie ") == (report, 3)


def test_only_missing_recipe_comes_before_other_cannot_errors():
    report = "cannot: no recipe Stew\n"
    assert run("# Soup\n", "scale", "2", "--only", "Stew") == (report, 3)


def test_only_leaves_other_recipes_without_cannot_error():
    source = "# Bread\n# Soup\nserves: 1\n"
    shown = "# Soup\nserves: 2\n"
    assert run(source, "scale", "2", "--only", "Soup") == (shown, 0)
    report = "cannot: no serves in Bread\n"
    assert run(source, "scale", "2", "--only", "bread") == (report, 3)


@EVERY
@pytest.mark.parametrize("title", ["Soup", "Stew"])
def test_only_reports_wrong_lines_of_other_recipes(command, title):
    source = "# Soup\n# Bread\noops\n"
    report = "line 3: unknown line\n"
    assert run(source, command, "--only", title) == (report, 1)


@pytest.mark.parametrize(
    "arguments, message",
    [
        (["--only"], "missing title"),
        (["bake", "--only"], "missing title"),
        (["check", "--only", ""], "missing title"),
        (["--only", " \t ", "check"], "missing title"),
        (["--only", "a", "--only"], "missing title"),
        (["--only", "a", "--only", " "], "missing title"),
        (["--only", "", "--only", "b"], "missing title"),
        (["--only", "a", "--only", "a"], "--only given twice"),
        (["bake", "--only", "a", "--only", "b"], "--only given twice"),
        (["--only", "a"], "missing command"),
        (["--only", "check"], "missing command"),
        (["--only", "a", "bake"], "unknown command bake"),
        (["--only=a", "check"], "unknown command --only=a"),
        (["check", "--only", "a", "b"], "too many arguments"),
        (["scale", "--only", "2"], "missing argument"),
        (["scale", "--only", "a", "x"], "bad servings"),
    ],
)
def test_wrong_call_with_only(arguments, message):
    result = start(arguments, b"water\n")
    assert result.returncode == 2
    assert result.stdout == b""
    assert result.stderr == f"usage: {message}\n".encode()


def test_only_title_keeps_its_bytes():
    title = os.fsdecode(b"a\xffb")
    result = start(["titles", "--only", title], b"# a\xffb\n# c\n")
    assert (result.stdout, result.returncode) == (b"a\xffb\n", 0)
    result = start(["titles", "--only", title], b"# c\n")
    expected = b"cannot: no recipe a\xffb\n"
    assert (result.stdout, result.returncode) == (expected, 3)


def test_only_holds_for_commands_to_come(program, monkeypatch, capfd):
    command = program.Command(lambda recipes: [r.title for r in recipes])
    monkeypatch.setitem(program.COMMANDS, "new", command)
    monkeypatch.setattr(program, "read_input", lambda: "# A\n# B\n")
    assert program.main(["--only", "b", "new"]) == 0
    assert capfd.readouterr() == ("B\n", "")


TAGGED = (
    "# Soup\ntags: Quick,  for \t guests \n"
    "# Bread\n- flour\n"
    "# Stew\ntags :cheap,quick\n"
)


def test_show_prints_tags_in_the_order_of_the_line():
    source = "# Soup\n tags:\tb ,  for   guests,A\nserves: 2\n"
    shown = "# Soup\ntags: b, for guests, A\nserves: 2\n"
    assert run(source, "show") == (shown, 0)


@pytest.mark.parametrize(
    "value",
    [
        "",
        "  ",
        ",",
        "quick,,cheap",
        "quick,",
        ",quick",
        "a, \t,b",
        "quick,quick",
        "Quick, cheap, qUICK",
        "for guests,for \t guests",
    ],
)
def test_bad_tags(value):
    source = f"# Soup\ntags: {value}\n"
    assert run(source, "check") == ("line 2: bad value\n", 1)


@pytest.mark.parametrize(
    "source, error",
    [
        ("tags: a", "line 1: no recipe yet"),
        ("# Soup\ntags: a\ntags: b", "line 3: given twice"),
        ("# Soup\n- water\ntags: a", "line 3: too late"),
        ("# Soup\nTags: a", "line 2: unknown line"),
    ],
)
def test_wrong_tags_line(source, error):
    assert run(source, "tags") == (f"{error}\n", 1)


def test_json_has_tags_between_time_and_ingredients():
    source = '# Soup\ntags: quick, for "guests"\ntime: 5 min\nserves: 2\n'
    expected = (
        '[{"title":"Soup","serves":2,"time":5,'
        '"tags":["quick","for \\"guests\\""],"ingredients":[],"steps":[]}]\n'
    )
    assert run(source, "json") == (expected, 0)


def test_scale_keeps_tags():
    source = "# Soup\nserves: 1\ntags: a, b\n"
    shown = "# Soup\nserves: 3\ntags: a, b\n"
    assert run(source, "scale", "3") == (shown, 0)


def test_tags_counts_recipes_in_the_order_of_names():
    expected = "cheap: 1\nfor guests: 1\nQuick: 2\n"
    assert run(TAGGED, "tags") == (expected, 0)


def test_tags_without_any_tag():
    assert run("# Soup\n", "tags") == ("nothing\n", 0)


@pytest.mark.parametrize(
    "tag, expected",
    [
        ("quick", "Soup\nStew\n"),
        (" FOR   guests\t", "Soup\n"),
        ("for", "nothing\n"),
        ("quick,cheap", "nothing\n"),
        ("", "nothing\n"),
    ],
)
def test_tagged(tag, expected):
    assert run(TAGGED, "tagged", tag) == (expected, 0)


def test_tags_and_tagged_answer_for_one_recipe_with_only():
    assert run(TAGGED, "tags", "--only", "stew") == ("cheap: 1\nquick: 1\n", 0)
    bread = run(TAGGED, "--only", "bread", "tagged", "quick")
    assert bread == ("nothing\n", 0)


def test_tag_that_is_not_utf_8():
    source = b"# Soup\ntags: \xff\n"
    result = start(["tagged", os.fsdecode(b"\xff")], source)
    assert (result.stdout, result.returncode) == (b"Soup\n", 0)


@pytest.mark.parametrize(
    "arguments, complaint",
    [
        (["tagged"], "missing argument"),
        (["tagged", "a", "b"], "too many arguments"),
        (["tags", "a"], "too many arguments"),
    ],
)
def test_wrong_call_of_tag_commands(arguments, complaint):
    result = start(arguments, b"water")
    assert result.returncode == 2
    assert result.stderr == f"usage: {complaint}\n".encode()


@pytest.mark.parametrize(
    "optional_line, shown",
    [
        ("- parsley: 5 g ?", "- parsley: 5 g ?"),
        ("- pepper?", "- pepper ?"),
        ("- pepper \t ? \t", "- pepper ?"),
        ("- egg:1 1/2?", "- egg: 1.5 ?"),
        ("- pepper??", "- pepper? ?"),
        ("- pepper ? ?", "- pepper ? ?"),
        ("- a?b", "- a?b"),
        ("- why?: 2", "- why?: 2"),
    ],
)
def test_show_optional_ingredients(optional_line, shown):
    expected = (f"# Soup\n{shown}\n", 0)
    assert run(f"# Soup\n{optional_line}\n", "show") == expected
    assert run(expected[0], "show") == expected


@pytest.mark.parametrize(
    "text, message",
    [
        ("?", "missing name"),
        (": 2 ?", "missing name"),
        ("egg: ?", "bad amount"),
        ("egg: 2 ??", "bad amount"),
    ],
)
def test_wrong_optional_ingredients(text, message):
    report = f"line 2: {message}\n"
    assert run(f"# Soup\n- {text}\n", "check") == (report, 1)


def test_question_marks_mean_nothing_in_titles_and_steps():
    source = "# Soup?\n> Salt?\n"
    assert run(source, "show") == (source, 0)


OPTIONAL = (
    "# Soup\nserves: 1\n- Parsley: 5 g ?\n- egg: 1\n- pepper?\n"
    "# Cake\nserves: 1\n- parsley: 1 g\n- EGG: 2 ?\n"
)


@pytest.mark.parametrize(
    "call, answer",
    [
        (["buy"], "egg: 1\nparsley: 1 g\n"),
        (["buy", "--all"], "egg: 3\nParsley: 6 g\npepper\n"),
        (["buy", "--only", "cake", "--all"], "EGG: 2\nparsley: 1 g\n"),
        (["names"], "egg\nParsley\npepper\n"),
        (
            ["scale", "2", "--only", "soup"],
            "# Soup\nserves: 2\n- Parsley: 10 g ?\n- egg: 2\n- pepper ?\n",
        ),
    ],
)
def test_commands_with_optional_ingredients(call, answer):
    assert run(OPTIONAL, *call) == (answer, 0)


def test_buy_with_only_optional_ingredients():
    source = "# Soup\n- salt ?\n"
    assert run(source, "buy") == ("nothing\n", 0)
    assert run(source, "buy", "--all") == ("salt\n", 0)


def test_json_has_optional_as_last_key():
    source = "# A\n- x: 1 g ?\n- y?\n- z\n"
    expected = (
        '[{"title":"A","ingredients":['
        '{"name":"x","amount":1,"unit":"g","optional":true},'
        '{"name":"y","optional":true},{"name":"z"}],"steps":[]}]\n'
    )
    assert run(source, "json") == (expected, 0)


PIZZA = "# Pizza\nserves: 2\n- @ dough : 2\n- Salt: 1 g\n# Dough\nserves: 4\n"
PIZZA += "- flour: 1 kg\n- salt: 10 g\n- yeast ?\n"


@pytest.mark.parametrize(
    "arguments, output",
    [
        (["check"], "ok\n"),
        (["titles"], "Pizza\nDough\n"),
        (["names"], "flour\nsalt\nyeast\n"),
        (["names", "--only", "pizza"], "flour\nsalt\nyeast\n"),
        (["buy"], "flour: 1.5 kg\nsalt: 16 g\n"),
        (["buy", "--all"], "flour: 1.5 kg\nsalt: 16 g\nyeast\n"),
        (["buy", "--only", "Pizza"], "flour: 500 g\nsalt: 6 g\n"),
        (["buy", "--only", "Dough"], "flour: 1 kg\nsalt: 10 g\n"),
        (
            ["scale", "3", "--only", "Pizza"],
            "# Pizza\nserves: 3\n- @dough: 3\n- Salt: 1.5 g\n",
        ),
    ],
)
def test_commands_with_a_recipe_inside(arguments, output):
    assert run(PIZZA, *arguments) == (output, 0)


def test_show_and_json_of_a_recipe_line():
    source = "# Dough\nserves: 1\n# Pizza\n- @Dough: 2\n- @Dough: 1 1/2?\n"
    shown = "# Dough\nserves: 1\n\n# Pizza\n- @Dough: 2\n- @Dough: 1.5 ?\n"
    assert run(source, "show") == (shown, 0)
    expected = (
        '"ingredients":[{"recipe":"Dough","amount":2},'
        '{"recipe":"Dough","amount":1.5,"optional":true}]'
    )
    assert expected in run(source, "json")[0]


@pytest.mark.parametrize(
    "ingredient, message",
    [
        ("@", "missing name"),
        ("@ : 2", "missing name"),
        ("@?", "missing name"),
        ("@Dough", "bad amount"),
        ("@Dough:", "bad amount"),
        ("@Dough: 0.0", "bad amount"),
        ("@Dough: 2 g", "bad amount"),
        ("@Nothing: 2 g", "bad amount"),
        ("@Nothing: 2", "unknown recipe"),
        ("@Plain: 2", "no serves"),
        ("@Soup: 2", "no serves"),
    ],
)
def test_wrong_recipe_lines(ingredient, message):
    source = f"# Soup\n- {ingredient}\n# Plain\n# Dough\nserves: 1\n"
    assert run(source, "check") == (f"line 2: {message}\n", 1)


def circular(*numbers):
    return "".join(f"line {number}: circular recipe\n" for number in numbers)


@pytest.mark.parametrize(
    "source, expected",
    [
        ("# A\nserves: 1\n- @a: 1\n", circular(3)),
        (
            "# A\nserves: 1\n- @B: 1?\n# B\nserves: 1\n- @A: 1\n",
            circular(3, 6),
        ),
        (
            # Two circles through A, and a line that leads into them.
            "# A\nserves: 1\n- @B: 1\n- @C: 1\n# B\nserves: 1\n- @A: 1\n"
            "# C\nserves: 1\n- @A: 1\n# D\nserves: 1\n- @A: 1\n",
            circular(3, 4, 7, 10),
        ),
        (
            "# A\n- @B: 1\n# B\nserves: 1\n- @A: 1\n",
            "line 5: no serves\n",
        ),
        (
            "# A\nserves: 1\n- @B: 1 g\n# B\nserves: 1\n- @A: 1\n",
            "line 3: bad amount\n",
        ),
        (
            "# A\nserves: 1\n# A\nserves: 1\n- @A: 1\n",
            "line 3: duplicate title\n",
        ),
    ],
)
def test_circles(source, expected):
    assert run(source, "check") == (expected, 1)


def test_first_wrong_line_comes_first_in_text_order():
    source = "# A\n- @B: 1\n- x:\n"
    assert run(source, "titles") == ("line 2: unknown recipe\n", 1)
    report = "line 2: unknown recipe\nline 3: bad amount\n"
    assert run(source, "check") == (report, 1)


def test_optional_recipe_line_makes_all_it_brings_optional():
    source = "# A\n- @B: 1 ?\n- x: 1\n# B\nserves: 1\n- Y: 1\n"
    only = ["--only", "A"]
    assert run(source, "buy", *only) == ("x: 1\n", 0)
    assert run(source, "buy", "--all", *only) == ("x: 1\nY: 1\n", 0)
    assert run(source, "names", *only) == ("x\nY\n", 0)


def test_first_spelling_is_the_one_in_the_place_of_the_recipe_line():
    source = "# A\n- @B: 1\n- egg\n# B\nserves: 1\n- EGG\n"
    assert run(source, "names") == ("EGG\n", 0)


def chain(length, uses):
    """Return recipes of which each uses the next one so many times."""
    recipes = [
        f"# R{i}\nserves: {uses}\n" + f"- @R{i + 1}: 1\n" * uses
        for i in range(length)
    ]
    return "".join(recipes) + f"# R{length}\nserves: 1\n- x: 1\n"


# Only the last recipe serves 1, so what it gets is used so many times.
@pytest.mark.parametrize("length, uses", [(3000, 1), (60, 2)])
def test_deep_and_often_used_recipes(length, uses):
    source = chain(length, uses)
    assert run(source, "buy", "--only", "R0") == (f"x: {uses}\n", 0)
    assert run(source, "names") == ("x\n", 0)


def test_long_circle():
    source = chain(2000, 1) + "- @R0: 1\n"
    output, code = run(source, "check")
    assert (output.count("circular recipe"), code) == (2001, 1)


def text_of(lines):
    return "".join(f"{line}\n" for line in lines)


@pytest.mark.parametrize(
    "home, needed, bought",
    [
        (["salt"], ["salt: 5 g", "salt", "egg: 1"], ["egg: 1"]),
        (["salt", "salt: 1 g"], ["salt: 5 kg"], ["nothing"]),
        (["SALT  "], ["salt: 1 cup"], ["nothing"]),
        (["flour: 1 kg"], ["flour: 1.5 kg"], ["flour: 500 g"]),
        (["flour: 500 g"], ["flour: 2 kg"], ["flour: 1.5 kg"]),
        (["x: 200 ml", "X: 0.3 l"], ["x: 1 l", "x: 0.5 l"], ["x: 1 l"]),
        (["egg: 2"], ["egg: 3", "egg: 1"], ["egg: 2"]),
        (["egg: 4"], ["egg: 3"], ["nothing"]),
        (["egg: 3"], ["egg: 3", "egg"], ["nothing"]),
        (["x: 1/3", "x: 2/3"], ["x: 1"], ["nothing"]),
        (["x: 1"], ["x: 1.001"], ["x: 0.01"]),
        (["x: 1 cup"], ["x: 2", "x: 3 g"], ["x: 2", "x: 3 g"]),
        (["x: 5"], ["x: 2", "x: 3 g"], ["x: 3 g"]),
        (["x: 1 cup"], ["x"], ["nothing"]),
        (["y"], ["x"], ["x"]),
        (["Flour: 1 g"], ["fLOUR: 3 g"], ["fLOUR: 2 g"]),
    ],
)
def test_buy_takes_away_what_is_at_home(home, needed, bought):
    source = text_of(f"+ {line}" for line in home) + "# A\n"
    source += text_of(f"- {line}" for line in needed)
    assert run(source, "buy") == (text_of(bought), 0)


def test_home_takes_away_from_optional_and_inner_ingredients():
    source = "+ flour: 600 g\n+ yeast\n" + PIZZA
    assert run(source, "buy", "--all") == ("flour: 900 g\nsalt: 16 g\n", 0)
    assert run(source, "buy", "--only", "Pizza") == ("salt: 6 g\n", 0)


def test_stock_adds_up_what_is_at_home():
    source = (
        "+ Salt: 1 g\n+flour: 600 g\n\t+  FLOUR : 1/2 kg\n+ salt\n"
        "+ egg: 2\n+ egg: 1 cup\n+ a  b ?\n+ @c: 1\n# A\n- x\n"
    )
    printed = ["@c: 1", "a b ?", "egg: 2", "egg: 1 cup", "flour: 1.1 kg"]
    printed.append("Salt")
    assert run(source, "stock") == (text_of(printed), 0)
    assert run(source, "stock", "--only", "a") == (text_of(printed), 0)


def test_stock_without_home_lines():
    assert run("# A\n- x\n", "stock") == ("nothing\n", 0)


def test_home_lines_are_not_shown_and_do_not_count_as_names():
    source = "+ X: 1\n# A\n- x: 2\n"
    assert run(source, "show") == ("# A\n- x: 2\n", 0)
    assert run(source, "names") == ("x\n", 0)
    expected = '[{"title":"A","ingredients":[{"name":"x","amount":2}],'
    assert run(source, "json") == (expected + '"steps":[]}]\n', 0)


@pytest.mark.parametrize(
    "source, wrong",
    [
        ("+", "1: missing text"),
        ("# A\n+ \t", "2: missing text"),
        ("# A\n+ : 0", "2: too late"),
        ("#\n+ x", "2: too late"),
        ("+ : 0", "1: missing name"),
        ("+ x:", "1: bad amount"),
        ("+ x: 0", "1: bad amount"),
        ("+ x: 1 g ?", "1: bad amount"),
    ],
)
def test_wrong_home_lines(source, wrong):
    output, code = run(source, "check")
    assert (output.splitlines()[-1], code) == (f"line {wrong}", 1)


def test_late_home_line_does_not_make_information_late():
    source = "# A\n+ x\nserves: 1\n"
    assert run(source, "check") == ("line 2: too late\n", 1)


WEEK = (
    "+ Salt: 1 g\n"
    "# Soup\nserves: 2\n- water: 1 l\n- salt: 2 g\n- Leek: 1\n- dill ?\n"
    "# Apple \t cake\nserves: 6\n- @dough: 2\n- apple: 3\n- salt: 1 g\n"
    "# Dough\nserves: 4\n- Flour: 1 kg\n- salt: 4 g\n"
    "# Stew\n- beef\n"
    "# a=b\nserves: 1\n- x: 1\n"
)


def test_plan_the_example():
    printed = (
        "apple: 6\nFlour: 1 kg\nLeek: 2\nsalt: 9 g\nwater: 2 l\n",
        0,
    )
    assert run(WEEK, "plan", "Soup=4", "Apple cake=12") == printed
    assert run(WEEK, "plan", "Apple cake=12", "Soup=4") == printed


@pytest.mark.parametrize(
    "wishes, printed",
    [
        # Servings of one recipe add up, however it is written.
        (["Soup=1", " SOUP =3"], ["Leek: 2", "salt: 3 g", "water: 2 l"]),
        # A recipe can be named and contained in a named one.
        (
            ["apple \t CAKE=6", "Dough=2"],
            ["apple: 3", "Flour: 1 kg", "salt: 4 g"],
        ),
        # What is at home is taken away once, and can be enough.
        (["Dough=1", "Dough=1"], ["Flour: 500 g", "salt: 1 g"]),
        (["a=b=3"], ["x: 3"]),
    ],
)
def test_plan_adds_up_the_wishes(wishes, printed):
    assert run(WEEK, "plan", *wishes) == (text_of(printed), 0)


def test_plan_with_nothing_to_buy():
    source = "+ x\n# A\nserves: 1\n- x: 5\n- y ?\n"
    assert run(source, "plan", "A=2") == ("nothing\n", 0)


def test_plan_spells_names_as_buy_does_in_text_order():
    source = "# A\nserves: 1\n- Egg: 1\n# B\nserves: 1\n- egg: 1\n"
    assert run(source, "plan", "B=1", "A=1") == ("Egg: 2\n", 0)


@pytest.mark.parametrize(
    "wishes, message",
    [
        ([], "missing argument"),
        (["Soup"], "bad argument"),
        ([""], "bad argument"),
        (["=2"], "bad argument"),
        ([" \t =2"], "bad argument"),
        (["--all"], "bad argument"),
        *(
            ([f"Soup={value}"], "bad servings")
            for value in ["", "0", "02", " 2", "2 ", "-1", "+1", "1.5", "x"]
        ),
        (["Soup=1", "Soup", "Soup=0"], "bad argument"),
        (["Soup=1", "Soup=0", "Soup"], "bad servings"),
    ],
)
def test_wrong_call_of_plan(wishes, message):
    result = start(["plan", *wishes], b"oops")
    assert (result.stdout, result.returncode) == (b"", 2)
    assert result.stderr == f"usage: {message}\n".encode()


@pytest.mark.parametrize(
    "wishes, message",
    [
        (["Pea \t pie =1"], "no recipe Pea pie"),
        (["sTEW=1"], "no serves in Stew"),
        (["Soup=1", "stew=1", "Pie=1"], "no serves in Stew"),
        (["Soup=1", "Pie=1", "Stew=1"], "no recipe Pie"),
    ],
)
def test_plan_needs_each_recipe_and_its_serves(wishes, message):
    assert run(WEEK, "plan", *wishes) == (f"cannot: {message}\n", 3)


def test_plan_reports_wrong_text_first():
    assert run("oops", "plan", "Pie=1") == ("line 1: unknown line\n", 1)


def test_plan_with_only():
    only = ["--only", "dough"]
    printed = "Flour: 250 g\n"
    assert run(WEEK, "plan", "Dough=1", *only) == (printed, 0)
    report = "cannot: no recipe Soup\n"
    assert run(WEEK, "plan", "Soup=1", *only) == (report, 3)


STEP_BREAD = "# Bread\nserves: 2\n- flour: 500 g\n- salt\n> Mix {flour} and {salt}.\n"


@pytest.mark.parametrize(
    "arguments, step",
    [
        (["show"], "> Mix 500 g flour and salt."),
        (["scale", "4"], "> Mix 1000 g flour and salt."),
        (["--only", "bread", "scale", "1"], "> Mix 250 g flour and salt."),
    ],
)
def test_amounts_inside_steps(arguments, step):
    output, code = run(STEP_BREAD, *arguments)
    assert (output.splitlines()[-1], code) == (step, 0)


def test_json_prints_filled_steps():
    output, code = run(STEP_BREAD, "json")
    assert json.loads(output)[0]["steps"] == ["Mix 500 g flour and salt."]
    assert code == 0


@pytest.mark.parametrize(
    "ingredients, step, printed",
    [
        ("- eggs: 2", "{eggs}", "2 eggs"),
        ("- Sea \t Salt ?", "{ sea   salt }", "Sea Salt"),
        ("- oil: 1 1/3 l ?", "{OIL}!", "1.33 l oil!"),
        ("- flour: 1500 g", "{flour}", "1500 g flour"),
        ("- a: 1\n- A: 2", "{a} {A}", "1 a 1 a"),
        ("- a{b", "{a{b}", "a{b"),
        ("- a", "} {a}} { b", "} a} { b"),
        ("- a", "{a}{a} {", "aa {"),
        ("- a", "{{ {", "{{ {"),
        ("- {a", "{{a}", "{a"),
    ],
)
def test_braces_in_steps(ingredients, step, printed):
    source = f"# X\n> {step}\n{ingredients}\n"
    output, code = run(source, "show")
    assert (output.splitlines()[-1], code) == (f"> {printed}", 0)


def test_step_names_a_used_recipe():
    source = "# Pie\n- @dough: 2\n> Roll {Dough}.\n# Dough\nserves: 1\n"
    assert "> Roll 2 dough.\n" in run(source, "show")[0]


@pytest.mark.parametrize(
    "source, wrong_lines",
    [
        ("# X\n> {}\n", [2]),
        ("# X\n- a\n> {a} {b} {c}\n", [3]),
        ("# X\n- a?\n> {a?}\n", [3]),
        ("+ a\n# X\n> {a}\n# Y\n- a\n", [3]),
        # Inside a used recipe
        ("# X\n- @Y: 1\n> {a}\n# Y\nserves: 1\n- a\n", [3]),
        ("# X\n- @Y: 1\n> {@Y}\n# Y\nserves: 1\n", [3]),
        # Wrong ingredient lines
        ("# X\n- a: 0\n> {a}\n", [2, 3]),
        ("# X\n- @Y: 1\n> {Y}\n", [2, 3]),
        ("# X\n- @Y: 1\n> {Y}\n# Y\n", [2, 3]),
        ("# X\nserves: 1\n- @X: 1\n> {X}\n", [3, 4]),
    ],
)
def test_unknown_ingredient_in_step(source, wrong_lines):
    output, code = run(source, "check")
    assert [int(line.split()[1][:-1]) for line in output.splitlines()] == wrong_lines
    assert "unknown ingredient" in output
    assert code == 1


def test_right_line_after_a_wrong_one_with_the_name_is_enough():
    source = "# X\n- @a: 1\n- a\n> {a}\n"
    assert run(source, "check") == ("line 2: unknown recipe\n", 1)


def test_unknown_ingredient_stops_other_commands():
    expected = ("line 2: unknown ingredient\n", 1)
    assert run("# X\n> {a}\n", "titles") == expected
