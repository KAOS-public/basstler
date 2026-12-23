import io
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import main  # noqa: E402
from errors import CannotError, UsageError  # noqa: E402

GOOD = b"# Soup\n"
WRONG = b"water\n"


@pytest.mark.parametrize("text", [GOOD, WRONG])
@pytest.mark.parametrize(
    "arguments, message",
    [
        ([], "missing command"),
        (["bake"], "unknown command bake"),
        (["bake", "a", "b"], "unknown command bake"),
        ([""], "unknown command "),
        (["Crème"], "unknown command Crème"),
        (["check", "titles"], "too many arguments"),
        (["titles", "x"], "too many arguments"),
        (["show", "x", "y"], "too many arguments"),
        (["names", "x"], "too many arguments"),
        (["buy", "x"], "bad argument"),
        (["time", "x"], "too many arguments"),
        (["tags", "x"], "too many arguments"),
        (["tagged"], "missing argument"),
        (["tagged", "a", "b"], "too many arguments"),
        (["scale"], "missing argument"),
        (["scale", "2", "3"], "too many arguments"),
        (["scale", "x", "3"], "too many arguments"),
    ],
)
def test_wrong_call(arguments, message, text):
    done = subprocess.run(
        [sys.executable, str(ROOT / "main.py"), *arguments],
        input=text,
        capture_output=True,
    )
    assert done.returncode == 2
    assert done.stdout == b""
    assert done.stderr.decode() == f"usage: {message}\n"


# A made-up command with two arguments checks what holds for any command.


def read_number(argument):
    if not argument.isdigit():
        raise UsageError(f"bad number {argument}")
    return int(argument)


def pick(recipes, first, second):
    if max(first, second) > len(recipes):
        raise CannotError("too few recipes")
    return [recipes[first - 1].title, recipes[second - 1].title]


@pytest.fixture
def call(monkeypatch, capsysbinary):
    command = main.Command(pick, (read_number, read_number))
    monkeypatch.setitem(main.COMMANDS, "pick", command)

    def call(arguments, text):
        stdin = io.TextIOWrapper(io.BytesIO(text))
        monkeypatch.setattr(sys, "stdin", stdin)
        code = main.main(arguments.split())
        out, err = capsysbinary.readouterr()
        return out.decode(), err.decode(), code

    return call


def test_right_call_and_text(call):
    assert call("pick 1 1", GOOD) == ("Soup\nSoup\n", "", 0)


@pytest.mark.parametrize("text", [GOOD, WRONG])
@pytest.mark.parametrize(
    "arguments, message",
    [
        ("pick", "missing argument"),
        ("pick x", "missing argument"),
        ("pick x y z", "too many arguments"),
        ("pick x y", "bad number x"),
        ("pick 1 y", "bad number y"),
    ],
)
def test_wrong_arguments(call, arguments, message, text):
    assert call(arguments, text) == ("", f"usage: {message}\n", 2)


def test_any_empty_list_is_nothing(call, monkeypatch):
    command = main.Command(lambda recipes: [])
    monkeypatch.setitem(main.COMMANDS, "none", command)
    assert call("none", GOOD) == ("nothing\n", "", 0)


def test_wrong_text_goes_before_what_it_lacks(call):
    assert call("pick 2 2", WRONG) == ("line 1: unknown line\n", "", 1)


def test_text_lacks_what_the_call_needs(call):
    assert call("pick 1 2", GOOD) == ("cannot: too few recipes\n", "", 3)
