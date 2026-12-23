"""The error rules for commands with arguments, shown with a made-up command.

The made-up command takes two arguments, more than any real one.
"""

import io
import sys

import pytest

import main
from errors import CannotError, UsageError
from names import Name


def read_word(text):
    if not "".join(text.split()).isalpha():
        raise UsageError(f"not a word {text}")
    return Name(text)


def find(recipes, first, second):
    titles = [recipe.title for recipe in recipes]
    for wanted in (first, second):
        if wanted not in titles:
            raise CannotError(f"no {wanted}")
    return [str(first), str(second)]


@pytest.mark.parametrize(
    "arguments, text, output, exit_code",
    [
        (["A", "B"], "# A\n# B", "A\nB\n", 0),
        ([], "bad", "usage: missing argument\n", 2),
        (["1"], "bad", "usage: missing argument\n", 2),
        (["1", "2", "3"], "bad", "usage: too many arguments\n", 2),
        (["1", "2"], "bad", "usage: not a word 1\n", 2),
        (["A", "2"], "bad", "usage: not a word 2\n", 2),
        (["A", "B"], "bad", "line 1: unknown line\n", 1),
        (["A", "B"], "# A", "cannot: no B\n", 3),
        (["a", "b"], "# A\n# B", "a\nb\n", 0),
        (["A", "Pea \t SOUP "], "# A", "cannot: no Pea SOUP\n", 3),
    ],
)
def test_order_of_errors(monkeypatch, capsys, arguments, text, output, exit_code):
    command = main.Command(find, (read_word, read_word))
    monkeypatch.setitem(main.COMMANDS, "find", command)
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(text.encode())))
    assert main.main(["find", *arguments]) == exit_code
    assert capsys.readouterr() == (output, "")
