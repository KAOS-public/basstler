import os
import subprocess
import sys

import pytest

from test_main import MAIN, call

TEXT = (
    b"# Bread\ntime: 1 h\n- Flour: 500 g\n- SALT\n"
    b"# Apple \t Soup\nserves: 2\ntime: 30 min\n- flour: 10 g\n- salt\n> Boil.\n"
)
SOUP_SHOWN = b"# Apple Soup\nserves: 2\ntime: 30 min\n- flour: 10 g\n- salt\n> Boil.\n"


@pytest.mark.parametrize(
    "command, output",
    [
        ("check", b"ok\n"),
        ("titles", b"Apple Soup\n"),
        ("show", SOUP_SHOWN),
        ("names", b"flour\nsalt\n"),
        ("buy", b"flour: 10 g\nsalt\n"),
        ("time", b"Apple Soup: 30 min\ntotal: 30 min\n"),
        (
            "json",
            b'[{"title":"Apple Soup","serves":2,"time":30,"ingredients":'
            b'[{"name":"flour","amount":10,"unit":"g"},{"name":"salt"}],'
            b'"steps":["Boil."]}]\n',
        ),
    ],
)
def test_every_command_answers_for_one_recipe(command, output):
    assert call([command, "--only", "apple soup"], TEXT) == (output, 0)
    assert call(["--only", " APPLE\t\tSOUP ", command], TEXT) == (output, 0)


@pytest.mark.parametrize(
    "arguments",
    [
        ["--only", "Apple Soup", "scale", "4"],
        ["scale", "--only", "Apple Soup", "4"],
        ["scale", "4", "--only", "Apple Soup"],
    ],
)
def test_other_recipes_cause_no_cannot_error(arguments):
    # Bread has no serves line.
    output = SOUP_SHOWN.replace(b"serves: 2", b"serves: 4").replace(b"10 g", b"20 g")
    assert call(arguments, TEXT) == (output, 0)


def test_the_chosen_recipe_still_causes_cannot_errors():
    result = call(["scale", "4", "--only", "bread"], TEXT)
    assert result == (b"cannot: no serves in Bread\n", 3)


def test_empty_list_of_the_chosen_recipe():
    assert call(["buy", "--only", "Tea"], b"# Tea\n# A\n- x") == (b"nothing\n", 0)


@pytest.mark.parametrize("arguments", [["check"], ["buy"], ["scale", "4"]])
@pytest.mark.parametrize("text", [b"", TEXT])
def test_no_such_recipe(arguments, text):
    result = call([*arguments, "--only", " Pea \t soup "], text)
    assert result == (b"cannot: no recipe Pea soup\n", 3)


def test_wrong_lines_of_other_recipes_are_reported():
    text = b"# Soup\n# Tea\n- x: 0\n"
    for title in ("Soup", "Cake"):
        result = call(["check", "--only", title], text)
        assert result == (b"line 3: bad amount\n", 1)


@pytest.mark.parametrize(
    "arguments, message",
    [
        (["--only"], "missing title"),
        (["bake", "--only"], "missing title"),
        (["check", "--only", ""], "missing title"),
        (["check", "--only", " \t "], "missing title"),
        (["--only", "A", "--only"], "missing title"),
        (["--only", "A", "--only", " "], "missing title"),
        (["--only", "", "--only", "A"], "missing title"),
        (["--only", "A", "--only", "A"], "--only given twice"),
        (["bake", "--only", "A", "--only", "B", "x"], "--only given twice"),
        (["--only", "A"], "missing command"),
        (["--only", "check"], "missing command"),
        (["--only", "A", "bake"], "unknown command bake"),
        (["check", "--only", "A", "x"], "too many arguments"),
        (["scale", "--only", "2"], "missing argument"),
        (["scale", "--only", "A", "0"], "bad servings"),
    ],
)
@pytest.mark.parametrize("text", [TEXT, b"wrong"])
def test_wrong_call(arguments, message, text):
    assert call(arguments, text) == (f"usage: {message}\n".encode(), 2)


@pytest.mark.parametrize("title", ["--only", "check", "-x"])
def test_what_follows_the_option_is_the_title(title):
    text = f"# {title}\n# B".encode()
    assert call(["--only", title, "titles"], text) == (f"{title}\n".encode(), 0)


def test_title_is_read_as_utf8_whatever_the_locale():
    # A locale whose own encoding of arguments is not UTF-8.
    ascii_locale = {"LC_ALL": "C", "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0"}
    result = subprocess.run(
        [sys.executable, str(MAIN), "titles", "--only", "Crème"],
        input="# Crème\n".encode(),
        capture_output=True,
        env={**os.environ, **ascii_locale},
    )
    assert (result.stdout, result.returncode) == ("Crème\n".encode(), 0)
