import sys

import pytest

from test_render import MAIN, rendered, run

sys.path.insert(0, str(MAIN.parent))

from render import join_parts  # noqa: E402

RULE = "-" * 60 + "\n"


@pytest.mark.parametrize("line", [".rule", ".rule ", ".rule \t "])
def test_rule(line):
    assert rendered(line) == RULE


@pytest.mark.parametrize("width", [20, 200])
def test_rule_fills_the_chosen_width(width):
    result = run(".rule", "render", "--width", str(width))
    assert result.returncode == 0
    assert result.stdout == "-" * width + "\n"


def test_rule_ends_and_starts_paragraphs():
    assert rendered("a\n.rule\nb") == f"a\n\n{RULE}\nb\n"


def test_neighbouring_rules_and_headings_are_separate_parts():
    text = "\n.rule\n.rule\n\n\n### a\n.rule\n\n"
    assert rendered(text) == f"{RULE}\n{RULE}\na\n\n{RULE}"


@pytest.mark.parametrize("line", [
    ".", "..", ". rule", ".5", "._rule", ".-", " .rule", "\t.rule", "a .rule",
])
def test_other_lines_with_dot_are_text(line):
    text = " ".join(line.split())
    assert rendered(f"x\n{line}\ny") == f"x {text} y\n"


def assert_text_error(text, line):
    result = run(text, "render")
    assert result.returncode == 1
    assert result.stdout == line + "\n"
    assert result.stderr == ""


@pytest.mark.parametrize("line, name", [
    (".foo", ".foo"), (".Rule", ".Rule"), (".RULE", ".RULE"),
    (".rules", ".rules"), (".rule-", ".rule-"), (".r", ".r"),
    (".a.b\tc", ".a.b"), (".foo  bar", ".foo"),
])
def test_unknown_directive(line, name):
    assert_text_error(line, f"line 1: unknown directive: {name}")


@pytest.mark.parametrize("line", [".rule x", ".rule\t-", ".rule  a  b "])
def test_unwanted_argument(line):
    assert_text_error(line, "line 1: bad argument: .rule")


@pytest.mark.parametrize("text, line", [
    ("a\n\n.foo\n", "line 3: unknown directive: .foo"),
    ("# a\r\n.rule\r\n.rule x\r\n", "line 3: bad argument: .rule"),
    (".rule x\n.foo\n", "line 1: bad argument: .rule"),
    (".foo\n.rule x\n", "line 1: unknown directive: .foo"),
])
def test_only_the_first_error_is_printed(text, line):
    assert_text_error(text, line)


def test_wrong_option_is_reported_before_the_text():
    result = run(".foo", "render", "--width", "1")
    assert result.returncode == 2
    assert result.stdout == "error: bad value: --width: 1\n"


@pytest.mark.parametrize("parts, output", [
    ([], ""),
    ([[]], ""),
    ([[], ["a"], [], [], ["b"], []], "a\n\nb\n"),
])
def test_part_that_prints_nothing_leaves_no_empty_line(parts, output):
    assert join_parts(parts) == output
