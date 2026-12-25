"""The rules for failures, shown with a command that takes arguments and can fail."""
import io
import sys

import pytest

import main
from errors import CannotError, UsageError


def read_word(argument):
    if not argument.isalpha():
        raise UsageError(f"bad word {argument}")
    return argument


def find(recipes, first, second):
    yield "found"
    raise CannotError(f"no {first} {second}")


@pytest.mark.parametrize(
    "arguments, text, output, code",
    [
        (["find"], "wrong", "usage: missing argument", 2),
        (["find", "1"], "wrong", "usage: missing argument", 2),
        (["find", "1", "2", "3"], "wrong", "usage: too many arguments", 2),
        (["find", "1", "2"], "wrong", "usage: bad word 1", 2),
        (["find", "a", "2"], "wrong", "usage: bad word 2", 2),
        (["find", "a", "b"], "wrong", "line 1: unknown line", 1),
        (["find", "a", "b"], "# Soup", "cannot: no a b", 3),
    ],
)
def test_order_and_output_of_errors(
    monkeypatch, capsysbinary, arguments, text, output, code
):
    command = main.Command(find, (read_word, read_word))
    monkeypatch.setitem(main.COMMANDS, "find", command)
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(text.encode())))
    assert main.main(arguments) == code
    assert capsysbinary.readouterr() == (f"{output}\n".encode(), b"")
