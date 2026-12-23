import sys
from pathlib import Path

import pytest

from test_render import render, run

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from directives import split_directive  # noqa: E402
from fill import join_parts  # noqa: E402

RULE = "-" * 60 + "\n"


@pytest.mark.parametrize("line", [".rule", ".rule  \t ", ".rule\r"])
def test_rule(line):
    assert render(line) == RULE


@pytest.mark.parametrize("width", [20, 200])
def test_rule_fills_the_width(width):
    assert render(".rule", "--width", str(width)) == "-" * width + "\n"


def test_rule_ends_paragraph_and_is_set_apart():
    expected = f"one\n\n{RULE}\ntwo\n"
    assert render("one\n.rule\ntwo") == expected
    assert render("one\n\n\n.rule\n\n\ntwo") == expected


def test_neighbouring_rules_and_headings():
    assert render(".rule\n.rule\n### a") == f"{RULE}\n{RULE}\na\n"


@pytest.mark.parametrize(
    "line",
    [" .rule", "\t.rule", ".", "..rule", ". rule", ".5", "._a", "a .rule",
     "# .foo"],
)
def test_lines_that_are_no_directive(line):
    printed = render(f"x\n{line}")
    assert line.split()[-1] in printed
    assert RULE not in printed


@pytest.mark.parametrize(
    "line, expected",
    [
        (".a", (".a", "")),
        (".a \t ", (".a", "")),
        (".a\t b \t\t c  ", (".a", "b c")),
        (".a-1.b c", (".a-1.b", "c")),
    ],
)
def test_split_directive(line, expected):
    assert split_directive(line) == expected


def assert_text_error(text, line):
    result = run(text, "render")
    assert result.returncode == 1
    assert result.stdout.decode().splitlines() == [line]


@pytest.mark.parametrize(
    "line, name",
    [(".foo", ".foo"), (".Rule", ".Rule"), (".rules", ".rules"),
     (".rule-", ".rule-"), (".foo\tbar", ".foo")],
)
def test_unknown_directive(line, name):
    assert_text_error(line, f"line 1: unknown directive: {name}")


@pytest.mark.parametrize("line", [".rule x", ".rule\t.rule", ".rule  - "])
def test_unwanted_argument(line):
    assert_text_error(line, "line 1: bad argument: .rule")


@pytest.mark.parametrize(
    "text, message",
    [
        ("# a\n\n.foo\n.rule x", "line 3: unknown directive: .foo"),
        ("a\r\n\r\n.rule x\r\n.foo", "line 3: bad argument: .rule"),
    ],
)
def test_first_error_is_reported_without_layout(text, message):
    assert_text_error(text, message)


def test_wrong_option_comes_before_wrong_text():
    result = run(".foo", "render", "--foo")
    assert result.returncode == 2
    assert result.stdout.splitlines() == [b"error: unknown option: --foo"]


@pytest.mark.parametrize(
    "parts, printed",
    [
        ([], ""),
        ([[]], ""),
        ([[], ["a"], [], [], ["b"], []], "a\n\nb\n"),
    ],
)
def test_parts_without_lines_leave_no_empty_line(parts, printed):
    assert join_parts(parts) == printed
