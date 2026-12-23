import pytest

from errors import TextError
from parse import Directive, blocks
from parts import end_lines, join_lines
from render import render


def error_of(text):
    with pytest.raises(TextError) as caught:
        render(text)
    return str(caught.value)


@pytest.mark.parametrize("width", [20, 60, 200])
def test_rule_prints_a_full_line(width):
    assert render(".rule", width=width) == "-" * width + "\n"


def test_rule_allows_blanks_after_its_name():
    assert render(".rule \t ") == "-" * 60 + "\n"


def test_directive_ends_a_paragraph_and_is_set_apart():
    line = "-" * 20
    printed = render("a\n.rule\nb\n\n\n.rule\n.rule", width=20)
    assert printed == f"a\n\n{line}\n\nb\n\n{line}\n\n{line}\n"


@pytest.mark.parametrize("line", [
    ".", "..rule", ". rule", ".1", "._a", ".-x", " .rule", "\t.rule", "a .rule",
])
def test_other_lines_with_a_dot_are_ordinary_text(line):
    expected = " ".join(["a", *line.split(), "b"]) + "\n"
    assert render(f"a\n{line}\nb") == expected


def test_reads_name_and_argument():
    directive, = blocks(".Ab-1.x \t two \t  words \t")
    assert directive == Directive(1, "Ab-1.x", "two words")


@pytest.mark.parametrize("name", [".foo", ".Rule", ".RULE", ".rule-", ".r"])
def test_unknown_directive(name):
    assert error_of(name) == f"line 1: unknown directive: {name}"


def test_unknown_directive_comes_before_its_argument():
    assert error_of(".foo x") == "line 1: unknown directive: .foo"


def test_rule_takes_no_argument():
    assert error_of(".rule x") == "line 1: bad argument: .rule"


@pytest.mark.parametrize("line_end", ["\n", "\r\n", "\r"])
def test_counts_every_line(line_end):
    lines = ["a", "b", "", "# T", ".rule", "c", ".foo"]
    assert error_of(line_end.join(lines)) == "line 7: unknown directive: .foo"


def test_reports_only_the_first_error():
    assert error_of(".rule x\n.foo") == "line 1: bad argument: .rule"


@pytest.mark.parametrize("parts, expected", [
    ([["a"], [], ["b"]], "a\n\nb\n"),
    ([[], ["a"], []], "a\n"),
    ([[], []], ""),
])
def test_a_part_that_prints_nothing_leaves_no_empty_line(parts, expected):
    assert end_lines(join_lines(parts)) == expected
