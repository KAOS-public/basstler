"""Every wrong line of a text is reported by "check"."""

import pytest
from test_main import run

from recipes import RecipeError, parse


def wrong_lines(text):
    with pytest.raises(RecipeError) as error:
        parse(text)
    return error.value.lines


def test_check_prints_one_line_for_each_wrong_line():
    result = run("check", text=b"# A\n- x: 0\n\n- y\nwater\n")
    assert result.stdout == b"line 2: bad amount\nline 5: unknown line\n"
    assert result.returncode == 1


@pytest.mark.parametrize(
    "arguments",
    [
        ("titles",),
        ("show",),
        ("names",),
        ("buy",),
        ("buy", "--all"),
        ("time",),
        ("scale", "2"),
        ("json",),
        ("tags",),
        ("tagged", "x"),
    ],
)
def test_other_commands_print_only_the_first(arguments):
    result = run(*arguments, text=b"# A\n- x: 0\nwater\n")
    assert (result.stdout, result.returncode) == (b"line 2: bad amount\n", 1)


@pytest.mark.parametrize("title", ["A", "Egg"])
def test_check_with_only_reports_every_wrong_line(title):
    result = run("check", "--only", title, text=b"x\n# A\ny\n")
    assert result.stdout == b"line 1: unknown line\nline 3: unknown line\n"
    assert result.returncode == 1


@pytest.mark.parametrize(
    "text, lines",
    [
        # A wrong title line starts a new recipe, also as the first title.
        ("#\nserves: 1\n- x\n> y", ["1: missing text"]),
        (
            "# A\nserves: 1\n- x\n# a\nserves: 2\n- y",
            ["4: duplicate title"],
        ),
        ("# A\n- x\n#\nserves: 2", ["3: missing text"]),
        (
            "# A\n# A\nserves: 0\nserves: 1",
            ["2: duplicate title", "3: bad value", "4: given twice"],
        ),
        ("#\n#", ["1: missing text", "2: missing text"]),
        ("# A\n# a\n# A", ["2: duplicate title", "3: duplicate title"]),
        # A wrong ingredient or step makes a later information line too late.
        ("# A\n-\nserves: 1", ["2: missing text", "3: too late"]),
        ("# A\n>\nserves: 1", ["2: missing text", "3: too late"]),
        ("# A\n- : 1\nserves: 1", ["2: missing name", "3: too late"]),
        ("# A\n- x: y\ntime: z", ["2: bad amount", "3: too late"]),
        # A key with a bad value has been given.
        (
            "# A\ntags: a,\ntags: b\ntime: 1 h",
            ["2: bad value", "3: given twice"],
        ),
        # Other wrong lines do not count as anything more.
        ("# A\nwater\nserves: 1", ["2: unknown line"]),
        (
            "- x\nserves: 1\n>\n# A\nserves: 1",
            ["1: no recipe yet", "2: no recipe yet", "3: missing text"],
        ),
        # Only the first fault of a line is told.
        ("# A\n- x\nserves: 0\nserves: 0", ["3: too late", "4: too late"]),
        ("-\n- : x", ["1: missing text", "2: no recipe yet"]),
    ],
)
def test_wrong_lines(text, lines):
    assert wrong_lines(text) == [f"line {line}" for line in lines]
