import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"
COMMANDS = ["check", "titles", "show", "names", "buy", "scale 2", "time", "json"]


def run(command, text):
    done = subprocess.run(
        [sys.executable, str(MAIN), *command.split()],
        input=text.encode(),
        capture_output=True,
    )
    return done.stdout.decode(), done.returncode


@pytest.mark.parametrize(
    "line, shown",
    [
        ("serves: 4", "serves: 4"),
        ("serves:1", "serves: 1"),
        (" \tserves \t:\t 10 \t", "serves: 10"),
        ("serves: " + "9" * 5000, "serves: " + "9" * 5000),
    ],
)
def test_show_information(line, shown):
    expected = f"# Soup\n{shown}\n"
    assert run("show", f"# Soup\n{line}") == (expected, 0)
    assert run("show", expected) == (expected, 0)


def test_information_stands_below_the_title_of_its_recipe():
    text = "# Soup\n\nserves: 4\n- water: 2 l\n# Tea\nserves: 1\n> Brew.\n# Bread"
    shown = "# Soup\nserves: 4\n- water: 2 l\n\n# Tea\nserves: 1\n> Brew.\n\n# Bread\n"
    assert run("show", text) == (shown, 0)


def test_information_changes_no_other_command():
    text = "# Soup\nserves: 4\n- water: 2 l\n"
    assert run("check", text) == ("ok\n", 0)
    assert run("titles", text) == ("Soup\n", 0)
    assert run("names", text) == ("water\n", 0)
    assert run("buy", text) == ("water: 2 l\n", 0)


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize(
    "line",
    [
        "serves 4",
        "serves",
        ": 4",
        ":",
        "Serves: 4",
        "SERVES: 4",
        "serve: 4",
        "my serves: 4",
        "Time: 4 min",
        "times: 4 min",
        "serves\u00a0: 4",
    ],
)
def test_unknown_line(command, line):
    assert run(command, f"# Soup\n{line}") == ("line 2: unknown line\n", 1)
    assert run(command, line) == ("line 1: unknown line\n", 1)


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize(
    "value",
    [
        "",
        "0",
        "04",
        "-1",
        "+1",
        "1.5",
        "1/2",
        "1 2",
        "four",
        "4 people",
        ": 4",
        "\u0663",
        "\u00a04",
    ],
)
def test_bad_value(command, value):
    text = f"# Soup\nserves: {value}\nwater"
    expected = "line 2: bad value\n"
    if command == "check":
        expected += "line 3: unknown line\n"
    assert run(command, text) == (expected, 1)


@pytest.mark.parametrize(
    "text, message",
    [
        ("serves: 0", "line 1: no recipe yet"),
        ("serves:\n# Soup", "line 1: no recipe yet"),
        ("# Soup\n- salt\nserves: 4", "line 3: too late"),
        ("# Soup\n> Boil.\nserves: 4", "line 3: too late"),
        ("# Soup\nserves: 4\n- salt\nserves: 0", "line 4: too late"),
        ("# Soup\nserves: 4\nserves: 4", "line 3: given twice"),
        ("# Soup\nserves: 4\nserves:", "line 3: given twice"),
    ],
)
def test_first_message_that_fits(text, message):
    assert run("check", text) == (message + "\n", 1)
