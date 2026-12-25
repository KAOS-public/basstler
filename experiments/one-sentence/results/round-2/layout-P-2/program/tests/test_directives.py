import pytest

from render import join_blocks, render
from test_render import run

RULE = "-" * 60 + "\n"


def assert_text_error(text, message):
    result = run(["render"], text)
    assert result.returncode == 1
    assert result.stdout == f"{message}\n".encode()
    assert result.stderr == b""


@pytest.mark.parametrize("line", [".rule", ".rule   ", ".rule\t", ".rule\r"])
def test_rule_is_a_full_line(line):
    assert render(line) == RULE


@pytest.mark.parametrize("width", [20, 200])
def test_rule_follows_width_option(width):
    result = run(["render", "--width", str(width)], ".rule\n")
    assert (result.returncode, result.stdout) == (0, b"-" * width + b"\n")


def test_directive_ends_paragraph_and_next_line_starts_anew():
    assert render("a\n.rule\nb") == f"a\n\n{RULE}\nb\n"


def test_neighbouring_parts_have_one_empty_line():
    text = "# T\n\n.rule\n.rule\n\n\n### U"
    assert render(text) == f"T\n=\n\n{RULE}\n{RULE}\nU\n"


def test_part_that_prints_nothing_leaves_no_empty_line():
    assert join_blocks([[], ["a"], [], [], ["b"], []]) == "a\n\nb\n"


@pytest.mark.parametrize("line", [
    ".", "..", "..rule", ". rule", ".5", ".-a", ".\trule", " .rule",
    "\t.rule", "a .rule",
])
def test_other_lines_with_dot_are_text(line):
    assert render(f"x\n{line}\ny") == " ".join(["x", *line.split(), "y"]) + "\n"


@pytest.mark.parametrize("line, name", [
    (".foo", ".foo"),
    (".Rule", ".Rule"),
    (".RULE", ".RULE"),
    (".rules", ".rules"),
    (".rule-", ".rule-"),
    (".r", ".r"),
    (".é", ".é"),
    (".foo  a b", ".foo"),
    (".foo\tx", ".foo"),
])
def test_unknown_directive(line, name):
    assert_text_error(line, f"line 1: unknown directive: {name}")


@pytest.mark.parametrize("line", [".rule x", ".rule\t-", ".rule  a   b "])
def test_rule_takes_no_argument(line):
    assert_text_error(line, "line 1: bad argument: .rule")


def test_error_prints_no_layout_and_counts_every_line():
    text = "# T\r\n\r\na\r\n.rule\r\n\r\n.foo\r\nb\r\n"
    assert_text_error(text, "line 6: unknown directive: .foo")


@pytest.mark.parametrize("text, message", [
    ("a\n.rule x\n.foo", "line 2: bad argument: .rule"),
    ("a\n.foo\n.rule x", "line 2: unknown directive: .foo"),
])
def test_first_error_stops_reading(text, message):
    assert_text_error(text, message)


def test_wrong_option_is_reported_before_the_text():
    result = run(["render", "--width", "1"], ".foo")
    assert result.returncode == 2
    assert result.stdout == b"error: bad value: --width: 1\n"
