"""The key tags and the commands tags and tagged."""

import pytest
from test_main import run

from recipes import RecipeError, parse
from tags import read_tags

TEXT = (
    b"# Green  Soup\ntags: quick,for  guests\nserves: 2\ntime: 1 h\n- x: 1\n"
    b"# Tea\ntags:\t QUICK \n"
    b"# Egg\n"
)


@pytest.mark.parametrize(
    "written, tags",
    [
        ("quick", ["quick"]),
        ("quick, for guests", ["quick", "for guests"]),
        (" \tb \t,\t for \t  guests ", ["b", "for guests"]),
        ("Stra\u00dfe,STRASSE", ["Stra\u00dfe", "STRASSE"]),
        ("a: b,#c", ["a: b", "#c"]),
    ],
)
def test_read_tags(written, tags):
    assert read_tags(written) == tags


BAD_VALUES = ["", " ", ",", "quick,,cheap", "quick, \t,cheap", ",quick", "quick,"]
BAD_VALUES += ["quick,quick", "quick, Quick", "for guests,a,for \t guests"]


@pytest.mark.parametrize(
    "text, message",
    [
        *((f"# Soup\ntags: {value}", "line 2: bad value") for value in BAD_VALUES),
        ("tags: a", "line 1: no recipe yet"),
        ("# A\ntags: a\ntags: b", "line 3: given twice"),
        ("# A\n- x\ntags: a", "line 3: too late"),
        ("# A\n> x\ntags: a", "line 3: too late"),
        ("# A\ntag: a", "line 2: unknown line"),
    ],
)
def test_wrong_lines(text, message):
    with pytest.raises(RecipeError, match=f"^{message}$"):
        parse(text)


@pytest.mark.parametrize(
    "arguments, output",
    [
        (
            ("show",),
            b"# Green Soup\ntags: quick, for guests\nserves: 2\ntime: 1 h\n- x: 1\n"
            b"\n# Tea\ntags: QUICK\n\n# Egg\n",
        ),
        (
            ("scale", "4", "--only", "green soup"),
            b"# Green Soup\ntags: quick, for guests\nserves: 4\ntime: 1 h\n- x: 2\n",
        ),
        (
            ("json",),
            b'[{"title":"Green Soup","serves":2,"time":60,'
            b'"tags":["quick","for guests"],'
            b'"ingredients":[{"name":"x","amount":1}],"steps":[]},'
            b'{"title":"Tea","tags":["QUICK"],"ingredients":[],"steps":[]},'
            b'{"title":"Egg","ingredients":[],"steps":[]}]\n',
        ),
        (("tags",), b"for guests: 1\nquick: 2\n"),
        (("tags", "--only", "Tea"), b"QUICK: 1\n"),
        (("tags", "--only", "Egg"), b"nothing\n"),
        (("tagged", "quick"), b"Green Soup\nTea\n"),
        (("tagged", " For \t GUESTS "), b"Green Soup\n"),
        (("tagged", "quick", "--only", "Tea"), b"Tea\n"),
        (("tagged", "quick", "--only", "Egg"), b"nothing\n"),
        (("tagged", "cheap"), b"nothing\n"),
        (("tagged", "guests"), b"nothing\n"),
        (("tagged", "quick,for guests"), b"nothing\n"),
        (("tagged", ""), b"nothing\n"),
        (("tagged", " \t "), b"nothing\n"),
    ],
)
def test_commands(arguments, output):
    result = run(*arguments, text=TEXT)
    assert (result.stdout, result.returncode) == (output, 0)


def test_bytes_that_are_not_utf_8():
    text = b"# A\ntags: cr\xe8me\n"
    assert run("tags", text=text).stdout == b"cr\xe8me: 1\n"
    assert run("tagged", b"cr\xe8me", text=text).stdout == b"A\n"


@pytest.mark.parametrize("arguments", [("tags",), ("tagged", "a")])
@pytest.mark.parametrize(
    "text, only, code, output",
    [
        (b"", (), 0, b"nothing\n"),
        (b"# A\ntags: a,a\n", (), 1, b"line 2: bad value\n"),
        (b"# A\n", ("--only", "B"), 3, b"cannot: no recipe B\n"),
    ],
)
def test_without_an_answer(arguments, text, only, code, output):
    result = run(*arguments, *only, text=text)
    assert (result.stdout, result.returncode) == (output, code)


@pytest.mark.parametrize(
    "arguments, message",
    [
        (("tags", "a"), b"too many arguments"),
        (("tagged",), b"missing argument"),
        (("tagged", "a", "b"), b"too many arguments"),
    ],
)
def test_wrong_call(arguments, message):
    result = run(*arguments, text=b"water\n")
    assert (result.stdout, result.returncode) == (b"", 2)
    assert result.stderr == b"usage: " + message + b"\n"
