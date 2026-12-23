"""The option --only <title>, which every command accepts."""

import pytest
from test_main import call_pick, run

TEXT = (
    b"# Green  Soup\nserves: 2\ntime: 90 min\n- Water: 1 l\n- salt\n> Boil it.\n"
    b"# Tea\n- water: 1 cup\n- SALT: 2 g\n"
)


@pytest.mark.parametrize(
    "arguments, output",
    [
        (("check",), b"ok\n"),
        (("titles",), b"Green Soup\n"),
        (
            ("show",),
            b"# Green Soup\nserves: 2\ntime: 1 h 30 min\n- Water: 1 l\n- salt\n"
            b"> Boil it.\n",
        ),
        (("names",), b"salt\nWater\n"),
        (("buy",), b"salt\nWater: 1 l\n"),
        (("time",), b"Green Soup: 1 h 30 min\ntotal: 1 h 30 min\n"),
        (
            ("scale", "4"),
            b"# Green Soup\nserves: 4\ntime: 1 h 30 min\n- Water: 2 l\n- salt\n"
            b"> Boil it.\n",
        ),
        (
            ("json",),
            b'[{"title":"Green Soup","serves":2,"time":90,"ingredients":'
            b'[{"name":"Water","amount":1,"unit":"l"},{"name":"salt"}],'
            b'"steps":["Boil it."]}]\n',
        ),
    ],
)
def test_every_command_answers_for_one_recipe(arguments, output):
    result = run(*arguments, "--only", "green soup", text=TEXT)
    assert (result.stdout, result.returncode) == (output, 0)


@pytest.mark.parametrize(
    "arguments",
    [
        ("--only", "Tea", "scale", "4"),
        ("scale", "--only", "Tea", "4"),
        ("scale", "4", "--only", " \t tEA "),
    ],
)
def test_option_stands_anywhere(arguments):
    result = run(*arguments, text=b"# Soup\n# Tea\nserves: 2\n- x: 1\n")
    assert result.stdout == b"# Tea\nserves: 4\n- x: 2\n"
    assert result.returncode == 0


@pytest.mark.parametrize(
    "title, text",
    [
        ("--only", b"# --only\n# Tea\n"),
        ("check", b"# Check\n# Tea\n"),
        (b"Cr\xe8me", b"# Cr\xe8me\n# Tea\n"),
    ],
)
def test_next_argument_is_always_the_title(title, text):
    result = run("titles", "--only", title, text=text)
    assert result.stdout == text.split(b"\n")[0][2:] + b"\n"
    assert result.returncode == 0


@pytest.mark.parametrize(
    "command, output",
    [("buy", b"nothing\n"), ("names", b"nothing\n"), ("time", b"nothing\n")],
)
def test_nothing_to_list(command, output):
    result = run(command, "--only", "Tea", text=b"# Soup\ntime: 1 h\n- x\n# Tea\n")
    assert (result.stdout, result.returncode) == (output, 0)


@pytest.mark.parametrize(
    "arguments", [("check",), ("titles",), ("buy",), ("scale", "2")]
)
@pytest.mark.parametrize("text", [b"", b"# Soup\n# Green Soup cold\n"])
def test_no_such_recipe(arguments, text):
    result = run(*arguments, "--only", " Green \t Soup ", text=text)
    assert result.stdout == b"cannot: no recipe Green Soup\n"
    assert result.returncode == 3


def test_missing_recipe_comes_before_other_needs(monkeypatch, capsysbinary):
    arguments = ["1", "1", "--only", "Egg"]
    result = call_pick(monkeypatch, capsysbinary, arguments, b"# Soup\n")
    assert result == (3, b"cannot: no recipe Egg\n", b"")


def test_selected_recipe_can_lack_something():
    text = b"# Soup\nserves: 1\n# Tea\n"
    result = run("scale", "2", "--only", "Tea", text=text)
    assert (result.stdout, result.returncode) == (b"cannot: no serves in Tea\n", 3)


@pytest.mark.parametrize("title", ["Soup", "Egg"])
def test_wrong_lines_of_other_recipes_are_reported(title):
    result = run("check", "--only", title, text=b"# Soup\n# Tea\nwater\n")
    assert (result.stdout, result.returncode) == (b"line 3: unknown line\n", 1)


@pytest.mark.parametrize(
    "call, message",
    [
        (("--only",), b"missing title"),
        (("check", "--only"), b"missing title"),
        (("check", "--only", ""), b"missing title"),
        (("check", "--only", " \t "), b"missing title"),
        (("bake", "--only", ""), b"missing title"),
        (("--only", "A", "--only"), b"missing title"),
        (("--only", "", "--only", "B"), b"missing title"),
        (("--only", "A", "--only", " "), b"missing title"),
        (("--only", "A", "--only", "B"), b"--only given twice"),
        (("bake", "--only", "A", "--only", "A"), b"--only given twice"),
        (("--only", "A"), b"missing command"),
        (("--only", "check"), b"missing command"),
        (("--only", "--only"), b"missing command"),
        (("bake", "--only", "A"), b"unknown command bake"),
        (("check", "x", "--only", "A"), b"too many arguments"),
        (("scale", "--only", "4"), b"missing argument"),
        (("scale", "--only", "A", "x"), b"bad servings"),
    ],
)
def test_wrong_call(call, message):
    result = run(*call, text=b"water\n")
    assert (result.stdout, result.returncode) == (b"", 2)
    assert result.stderr == b"usage: " + message + b"\n"
