import os
import subprocess
import sys

import pytest
from test_main import COMMANDS, MAIN

TEXT = (
    "# Tomato Soup\nserves: 2\ntime: 20 min\n- water: 1 l\n- salt\n> Boil.\n"
    "# Bread\n- flour: 1 kg\n- water: 2 l\n"
)
SOUP_JSON = (
    '[{"title":"Tomato Soup","serves":2,"time":20,"ingredients":'
    '[{"name":"water","amount":1,"unit":"l"},{"name":"salt"}],'
    '"steps":["Boil."]}]'
)


def call(arguments, text=TEXT, **env):
    done = subprocess.run(
        [sys.executable, str(MAIN), *arguments],
        input=text.encode(),
        capture_output=True,
        env={**os.environ, **env},
    )
    return done.stdout.decode(), done.stderr.decode(), done.returncode


@pytest.mark.parametrize(
    "command, printed",
    [
        ("check", "ok"),
        ("titles", "Tomato Soup"),
        (
            "show",
            "# Tomato Soup\nserves: 2\ntime: 20 min\n- water: 1 l\n- salt\n> Boil.",
        ),
        ("names", "salt\nwater"),
        ("buy", "salt\nwater: 1 l"),
        (
            "scale 4",
            "# Tomato Soup\nserves: 4\ntime: 20 min\n- water: 2 l\n- salt\n> Boil.",
        ),
        ("time", "Tomato Soup: 20 min\ntotal: 20 min"),
        ("json", SOUP_JSON),
        ("tags", "nothing"),
        ("tagged quick", "nothing"),
    ],
)
def test_every_command_answers_for_one_recipe(command, printed):
    arguments = [*command.split(), "--only", "Tomato Soup"]
    assert call(arguments) == (printed + "\n", "", 0)


@pytest.mark.parametrize(
    "arguments",
    [
        ["--only", "Tomato Soup", "scale", "4"],
        ["scale", "--only", "Tomato Soup", "4"],
        ["scale", "4", "--only", " \ttomato \t SOUP "],
    ],
)
def test_option_anywhere_and_title_compared_as_name(arguments):
    assert call(arguments) == call(["scale", "4", "--only", "Tomato Soup"])
    assert call(arguments)[2] == 0


@pytest.mark.parametrize("title", ["--only", "buy", "2", "\u00a0"])
def test_argument_after_option_is_always_the_title(title):
    printed = f"cannot: no recipe {title}\n"
    assert call(["--only", title, "check"]) == (printed, "", 3)


def test_recipe_with_the_title_of_the_option():
    assert call(["--only", "--only", "titles"], "# --only\n# Tea") == (
        "--only\n",
        "",
        0,
    )


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize("text", ["", TEXT])
def test_no_recipe_with_the_title(command, text):
    arguments = [*command.split(), "--only", " Green \t tea "]
    assert call(arguments, text) == ("cannot: no recipe Green tea\n", "", 3)


def test_other_recipes_cause_no_cannot_error():
    assert call(["scale", "4", "--only", "Tomato Soup"])[2] == 0
    missing = "cannot: no serves in Bread\n"
    assert call(["scale", "4", "--only", "Bread"]) == (missing, "", 3)


@pytest.mark.parametrize(
    "line, message",
    [("water", "unknown line"), ("# tomato soup", "duplicate title")],
)
@pytest.mark.parametrize("title", ["Tomato Soup", "Tea"])
def test_wrong_lines_of_other_recipes_are_reported(title, line, message):
    text = f"# Tomato Soup\n# Bread\n{line}"
    printed = f"line 3: {message}\n"
    assert call(["check", "--only", title], text) == (printed, "", 1)


@pytest.mark.parametrize(
    "arguments, message",
    [
        (["--only"], "missing title"),
        (["buy", "--only"], "missing title"),
        (["--only", ""], "missing title"),
        (["bake", "--only", " \t "], "missing title"),
        (["--only", "a", "--only"], "missing title"),
        (["--only", "", "--only", "a"], "missing title"),
        (["--only", "a", "--only", "a"], "--only given twice"),
        (["bake", "--only", "a", "x", "--only", "b"], "--only given twice"),
        (["--only", "a"], "missing command"),
        (["--only", "buy"], "missing command"),
        (["bake", "--only", "a"], "unknown command bake"),
        (["scale", "--only", "2"], "missing argument"),
        (["scale", "x", "--only", "a"], "bad servings"),
        (["--only", "a", "buy", "x"], "bad argument"),
        (["--only", "--only", "a"], "unknown command a"),
    ],
)
def test_wrong_call(arguments, message):
    assert call(arguments, "water") == ("", f"usage: {message}\n", 2)


def test_title_outside_ascii_in_any_locale():
    env = {"LC_ALL": "C", "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0"}
    arguments = ["titles", "--only", "CRÈME"]
    assert call(arguments, "# Crème\n# Tea", **env) == ("Crème\n", "", 0)
