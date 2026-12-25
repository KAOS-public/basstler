"""Errors of commands that take arguments or need something from the text.

No command of today does either, so a stand-in command is added.
"""

import io
import sys

import pytest

import main
from errors import CannotError, UsageError


def read_number(argument):
    if not argument.isdigit():
        raise UsageError(f"bad number {argument}")
    return int(argument)


def pick(recipes, first, second):
    if max(first, second) > len(recipes):
        raise CannotError("too few recipes")
    return [recipes[first - 1].title, recipes[second - 1].title]


@pytest.fixture
def call(monkeypatch, capsys):
    command = main.Command(pick, (read_number, read_number))
    monkeypatch.setitem(main.COMMANDS, "pick", command)

    def call(arguments, text):
        contents = {"stdin": text.encode(), "stdout": b"", "stderr": b""}
        for name, content in contents.items():
            stream = io.TextIOWrapper(io.BytesIO(content))
            monkeypatch.setattr(sys, name, stream)
        exit_code = main.main(arguments)
        outputs = []
        for stream in (sys.stdout, sys.stderr):
            stream.flush()
            outputs.append(stream.buffer.getvalue().decode())
        return exit_code, *outputs

    return call


TWO = "# Soup\n# Bread\n"


def test_success(call):
    assert call(["pick", "2", "1"], TWO) == (0, "Bread\nSoup\n", "")


@pytest.mark.parametrize("text", [TWO, "bad"])
@pytest.mark.parametrize(
    "arguments, message",
    [
        (["pick"], "missing argument"),
        (["pick", "x"], "missing argument"),
        (["pick", "x", "y", "z"], "too many arguments"),
        (["pick", "x", "y"], "bad number x"),
        (["pick", "1", "y"], "bad number y"),
    ],
)
def test_wrong_call(call, arguments, message, text):
    assert call(arguments, text) == (2, "", f"usage: {message}\n")


def test_wrong_text_goes_before_cannot(call):
    assert call(["pick", "1", "9"], "# Soup\nbad") == (1, "line 2: unknown line\n", "")


def test_cannot(call):
    assert call(["pick", "1", "3"], TWO) == (3, "cannot: too few recipes\n", "")
