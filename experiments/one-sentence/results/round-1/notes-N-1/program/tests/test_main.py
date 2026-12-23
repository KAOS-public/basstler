import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"
SOUP = "# Soup\n- water\n> Boil it.\n"


def run(text, *arguments):
    return subprocess.run(
        [sys.executable, str(MAIN), *arguments],
        input=text.encode("utf-8"),
        capture_output=True,
    )


def assert_prints(text, command, output, exit_code=0):
    result = run(text, command)
    assert result.stdout.decode("utf-8") == output
    assert result.returncode == exit_code


@pytest.mark.parametrize("text", ["", "\n \t\n", SOUP, "# Soup", "# A\n# B\n"])
def test_check_accepts(text):
    assert_prints(text, "check", "ok\n")


@pytest.mark.parametrize(
    "text, output",
    [
        (SOUP, "Soup\n"),
        ("# Soup\n- salt\n# Bread\n# Stew\n", "Soup\nBread\nStew\n"),
        (" \t#Soup \t\n\n  -water\n\t>\tBoil it.", "Soup\n"),
        ("#  \t Pea  \t soup\n", "Pea soup\n"),
        ("## Crème\n", "# Crème\n"),
        ("", "nothing\n"),
        ("\n  \n", "nothing\n"),
    ],
)
def test_titles(text, output):
    assert_prints(text, "titles", output)


@pytest.mark.parametrize("command", ["check", "titles", "show", "names", "buy", "time", "json"])
@pytest.mark.parametrize(
    "text, output",
    [
        ("Soup", "line 1: unknown line\n"),
        ("# Soup\n\n \nwater\n", "line 4: unknown line\n"),
        ("# Soup\n\f\n", "line 2: unknown line\n"),
        ("#", "line 1: missing text\n"),
        ("# Soup\n  - \t\n", "line 2: missing text\n"),
        ("# Soup\n>", "line 2: missing text\n"),
        ("-", "line 1: missing text\n"),
        ("- water", "line 1: no recipe yet\n"),
        ("\n> Boil it.\n# Soup", "line 2: no recipe yet\n"),
        ("# Soup\nbad\n-\n", "line 2: unknown line\n"),
        ("# Soup\n# Soup", "line 2: duplicate title\n"),
        ("#Pea soup\n- salt\n\n# \tPEA \t  Soup \nbad", "line 4: duplicate title\n"),
        ("# Crème\n# CRÈME", "line 2: duplicate title\n"),
        ("# A\nbad\n# A", "line 2: unknown line\n"),
        ("# A\n- : 3", "line 2: missing name\n"),
        ("# A\n-:", "line 2: missing name\n"),
        ("# A\n- : x", "line 2: missing name\n"),
        ("- : x", "line 1: no recipe yet\n"),
        ("# A\n- flour:", "line 2: bad amount\n"),
        ("# A\n- flour: 200g", "line 2: bad amount\n"),
        ("# A\n- egg: 0", "line 2: bad amount\n"),
        ("# A\n- egg: 03", "line 2: bad amount\n"),
        ("# A\n- egg: -1", "line 2: bad amount\n"),
        ("# A\n- egg: 0.0", "line 2: bad amount\n"),
        ("# A\n- egg: 0.000 g", "line 2: bad amount\n"),
        ("# A\n- egg: 00.5", "line 2: bad amount\n"),
        ("# A\n- egg: 01.5", "line 2: bad amount\n"),
        ("# A\n- egg: .5", "line 2: bad amount\n"),
        ("# A\n- egg: 5.", "line 2: bad amount\n"),
        ("# A\n- egg: 1,5", "line 2: bad amount\n"),
        ("# A\n- egg: 1.2.3", "line 2: bad amount\n"),
        ("# A\n- egg: 0/2", "line 2: bad amount\n"),
        ("# A\n- egg: 1/0", "line 2: bad amount\n"),
        ("# A\n- egg: 01/2", "line 2: bad amount\n"),
        ("# A\n- egg: 1/02", "line 2: bad amount\n"),
        ("# A\n- egg: 0 1/2", "line 2: bad amount\n"),
        ("# A\n- egg: 01 1/2", "line 2: bad amount\n"),
        ("# A\n- egg: 1 /2", "line 2: bad amount\n"),
        ("# A\n- egg: 1/ 2", "line 2: bad amount\n"),
        ("# A\n- egg: 1 / 2", "line 2: bad amount\n"),
        ("# A\n- egg: 1/2cup", "line 2: bad amount\n"),
        ("# A\n- egg: 0.5l", "line 2: bad amount\n"),
        ("# A\n- egg: 1.5 1/2", "line 2: bad amount\n"),
        ("# A\n- egg: 1 2", "line 2: bad amount\n"),
        ("# A\n- egg: 1 1.5", "line 2: bad amount\n"),
        ("# A\n- egg: 1/2/3", "line 2: bad amount\n"),
        ("# A\n- egg: 1/2.5", "line 2: bad amount\n"),
        ("# A\n- egg: 1.5/2", "line 2: bad amount\n"),
        ("# A\n- egg: -0.5", "line 2: bad amount\n"),
        ("# A\n- egg: \u0663", "line 2: bad amount\n"),
        ("# A\n- egg: 1\u00a0g", "line 2: bad amount\n"),
        ("# A\n- milk: 1 L", "line 2: bad amount\n"),
        ("# A\n- milk: 1 fl oz", "line 2: bad amount\n"),
        ("# A\n- a: b: 1", "line 2: bad amount\n"),
        ("# A\n- egg: x\n- : 1", "line 2: bad amount\n"),
    ],
)
def test_first_wrong_line(command, text, output):
    result = run(text, command)
    lines = result.stdout.decode("utf-8").splitlines(keepends=True)
    if command == "check":
        # It goes on to the later wrong lines, see test_all_errors.py.
        lines = lines[:1]
    assert lines == [output]
    assert result.returncode == 1


@pytest.mark.parametrize("text", [SOUP, "", "bad"])
@pytest.mark.parametrize(
    "arguments, output",
    [
        ((), "usage: missing command\n"),
        (("bake",), "usage: unknown command bake\n"),
        (("bake", "a", "b"), "usage: unknown command bake\n"),
        (("",), "usage: unknown command \n"),
        (("Crème",), "usage: unknown command Crème\n"),
        (("check", "titles"), "usage: too many arguments\n"),
        (("titles", "x"), "usage: too many arguments\n"),
        (("show", ""), "usage: too many arguments\n"),
        (("names", "x"), "usage: too many arguments\n"),
        (("buy", "x"), "usage: bad argument\n"),
        (("time", "x"), "usage: too many arguments\n"),
        (("json", "x"), "usage: too many arguments\n"),
    ],
)
def test_wrong_call(text, arguments, output):
    result = run(text, *arguments)
    assert result.stdout.decode("utf-8") == output
    assert result.stderr == b""
    assert result.returncode == 2


@pytest.mark.skipif(sys.platform != "linux", reason="needs raw bytes as argument")
def test_unknown_command_that_is_not_utf8():
    result = run(SOUP, b"\xff")
    assert result.stdout == b"usage: unknown command \xff\n"
    assert result.returncode == 2


@pytest.mark.parametrize(
    "text, shown",
    [
        ("", "nothing\n"),
        (" \n\t\n", "nothing\n"),
        ("#Soup", "# Soup\n"),
        (
            "# Soup\n- water: 2 l\n- salt\n> Boil it.\n",
            "# Soup\n- water: 2 l\n- salt\n> Boil it.\n",
        ),
        (
            "#Soup\n>Boil: 0\n\n -egg \t:3\n>  Serve.\n-flour:200 \t g\n\n\n#  Tea",
            "# Soup\n- egg: 3\n- flour: 200 g\n> Boil: 0\n> Serve.\n\n# Tea\n",
        ),
    ],
)
def test_show(text, shown):
    assert_prints(text, "show", shown)


@pytest.mark.parametrize(
    "written, printed",
    [
        ("0.5", "0.5"),
        ("2.50", "2.5"),
        ("2.00", "2"),
        ("100", "100"),
        ("10.0", "10"),
        ("1/3", "0.33"),
        ("2/3", "0.67"),
        ("1/8", "0.13"),
        ("4/2", "2"),
        ("3/2", "1.5"),
        ("1 1/2", "1.5"),
        ("2 \t 1/4", "2.25"),
        ("1.005", "1.01"),
        ("1.00499999999999999999", "1"),
        ("0.999", "1"),
        ("0.005", "0.01"),
        ("0.001", "0.01"),
        ("1/1000", "0.01"),
        ("12345678901234567890.125", "12345678901234567890.13"),
        pytest.param("7" * 5000, "7" * 5000, id="very long"),
    ],
)
def test_show_prints_amounts_rounded(written, printed):
    text = f"# A\n- x: {written} g\n"
    assert_prints(text, "show", f"# A\n- x: {printed} g\n")


@pytest.mark.parametrize(
    "text, tidied",
    [
        (
            "#  Olive \t Bread\n-Olive  \t Oil : 2 l\n- olive oil\n-  SEA\tsalt\n",
            "# Olive Bread\n- Olive Oil: 2 l\n- olive oil\n- SEA salt\n",
        ),
        # Steps are not names: their blanks stay.
        ("# A\n> Stir  it.", "# A\n> Stir  it.\n"),
    ],
)
def test_show_prints_names_with_single_spaces(text, tidied):
    assert_prints(text, "show", tidied)


@pytest.mark.parametrize(
    "text",
    ["# Maße\n# MASSE", "# Pea soup\n# Peasoup", "# A\u00a0B\n# A B"],
)
def test_titles_that_are_not_the_same(text):
    assert_prints(text, "check", "ok\n")


@pytest.mark.parametrize(
    "text, output",
    [
        ("", "nothing\n"),
        ("# Soup\n> Boil it.\n# Tea\n", "nothing\n"),
        ("# A\n- salt\n- egg: 2\n# B\n- flour: 200 g\n", "egg\nflour\nsalt\n"),
        # Once each, in the spelling of the first place.
        (
            "# A\n- Olive \t Oil: 1 l\n- olive oil\n# B\n- OLIVE  OIL: 2 cup\n",
            "Olive Oil\n",
        ),
        # Small letters decide the order, not the spelling.
        ("# A\n- banana\n- Cherry\n- apple\n", "apple\nbanana\nCherry\n"),
        # By Unicode number: a space before letters, "z" before "ä".
        (
            "# A\n- Äpfel\n- zucchini\n- seasalt\n- sea salt\n- sea\n",
            "sea\nsea salt\nseasalt\nzucchini\nÄpfel\n",
        ),
    ],
)
def test_names(text, output):
    assert_prints(text, "names", output)


@pytest.mark.parametrize(
    "text, output",
    [
        ("", "nothing\n"),
        ("# Soup\n> Boil it.\n# Tea\n", "nothing\n"),
        # The example of the requirement.
        (
            "# Soup\n- water: 2 l\n- salt\n- egg: 1\n"
            "# Cake\n- flour: 1/2 kg\n- egg: 3\n- water: 1 cup\n- salt: 2 g\n",
            "egg: 4\nflour: 500 g\nsalt: 2 g\nwater: 1 cup\nwater: 2 l\n",
        ),
        # Once per name, also within one recipe.
        ("# A\n- salt\n- salt\n# B\n- salt\n", "salt\n"),
        # No unit first, then by unit.
        (
            "# A\n- x: 1 cup\n- x: 2\n- x: 3 bag\n# B\n- x: 4\n- x\n",
            "x: 6\nx: 3 bag\nx: 1 cup\n",
        ),
        # Exact sums, rounded only when printed.
        ("# A\n- x: 1/3\n- x: 1/3\n- x: 1/3\n", "x: 1\n"),
        ("# A\n- x: 0.004 g\n- x: 0.004 g\n", "x: 0.01 g\n"),
        ("# A\n- x: 0.001\n", "x: 0.01\n"),
        # The spelling of the first place, with or without an amount.
        (
            "# A\n- Olive \t Oil\n# B\n- olive oil: 1 l\n- OLIVE OIL: 2 cup\n",
            "Olive Oil: 2 cup\nOlive Oil: 1 l\n",
        ),
        ("# A\n- EGG: 1\n# B\n- egg\n- Egg: 1\n", "EGG: 2\n"),
        # Names in small letters decide the order.
        ("# A\n- banana\n- Cherry: 1\n- apple\n", "apple\nbanana\nCherry: 1\n"),
    ],
)
def test_buy(text, output):
    assert_prints(text, "buy", output)


@pytest.mark.parametrize(
    "text, output",
    [
        ("", "nothing\n"),
        ("# Soup\n- water\n", "nothing\n"),
        (
            "#  Pea  soup\ntime: 90 min\n# Tea\n# Cake\ntime: 45 min\n",
            "Pea soup: 1 h 30 min\nCake: 45 min\ntotal: 2 h 15 min\n",
        ),
    ],
)
def test_time(text, output):
    assert_prints(text, "time", output)
