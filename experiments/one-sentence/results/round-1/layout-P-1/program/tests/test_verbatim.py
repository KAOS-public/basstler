import pytest

from helpers import error_of
from render import render
from verbatim import read_verbatim_lines


def verbatim(*lines):
    return "\n".join([".verbatim", *lines, ".end"])


def test_text_is_printed_as_in_the_requirement():
    assert render(".verbatim\nif x:\n    .rule\n.end\n") == (
        "if x:\n    .rule\n"
    )


def test_reading_stops_after_the_closing_line():
    lines = iter(enumerate(["a", ".end", "b"], start=2))
    assert read_verbatim_lines(lines, 1) == ["a"]
    assert list(lines) == [(4, "b")]


def test_spaces_and_blank_lines_are_kept():
    text = verbatim("", "  a   b  ", " \t ", "c", "")
    assert render(text) == "\n  a   b\n\nc\n\n"


def test_every_tab_that_is_left_becomes_four_spaces():
    assert render(verbatim("\ta\t\tb \t")) == "    a        b\n"
    assert render(verbatim("ab\tc")) == "ab    c\n"


@pytest.mark.parametrize("line", [
    "# Title", "- item", "+ item", ".rule", ".foo", ".box", ".verbatim",
    ".align right", ".end now", " .end", "\t.end", ".ending", ".End",
])
def test_nothing_inside_has_a_meaning(line):
    printed = line.replace("\t", "    ")
    assert render(verbatim(line)) == printed + "\n"


@pytest.mark.parametrize("end", [".end", ".end   ", ".end \t"])
def test_blanks_may_follow_the_closing_end(end):
    assert render(f".verbatim \t\na\n{end}\nb") == "a\n\nb\n"


@pytest.mark.parametrize("width", [20, 60])
def test_long_lines_stay_whole(width):
    line = "word " * 30 + "x" * 80
    assert render(verbatim(line), width) == line + "\n"


@pytest.mark.parametrize("alignment", ["right", "center", "justify"])
def test_verbatim_text_is_not_aligned(alignment):
    text = f".align {alignment}\n" + verbatim("a b", "c")
    assert render(text) == "a b\nc\n"


def test_block_is_one_part_that_ends_paragraphs_and_lists():
    text = "a\n" + verbatim("b", "c") + "\nd\n+ e\n" + verbatim("f") + "\n+ g"
    assert render(text) == "a\n\nb\nc\n\nd\n\n1. e\n\nf\n\n1. g\n"


def test_block_without_lines_prints_nothing():
    assert render(verbatim()) == ""
    assert render("a\n" + verbatim() + "\nb") == "a\n\nb\n"


def test_block_of_one_blank_line_prints_an_empty_line():
    assert render(verbatim("")) == "\n"
    assert render("a\n" + verbatim("") + "\nb") == "a\n\n\n\nb\n"


def test_block_stands_in_a_box():
    text = ".box\n" + verbatim("", " a  b") + "\n.end"
    assert render(text, width=12) == (
        "+----------+\n"
        "|          |\n"
        "|  a  b    |\n"
        "+----------+\n"
    )


def test_end_inside_a_box_closes_the_verbatim_block_first():
    text = ".box\n" + verbatim("a", ".end ") + "\n.end"
    assert error_of(text) == "line 6: nothing to end"


def test_long_line_pushes_the_side_of_its_box_outwards():
    text = ".box\n" + verbatim("x" * 10, "y") + "\n.end"
    assert render(text, width=12) == (
        "+----------+\n"
        "| xxxxxxxxxx |\n"
        "| y        |\n"
        "+----------+\n"
    )


@pytest.mark.parametrize("text, message", [
    (".verbatim x", "line 1: bad argument: .verbatim"),
    (".verbatim", "line 1: not closed: .verbatim"),
    ("a\n.verbatim\n .end\n.foo", "line 2: not closed: .verbatim"),
    (".box\n.verbatim\n.end", "line 1: not closed: .box"),
    (".box\n.verbatim", "line 2: not closed: .verbatim"),
    (".verbatim\n.foo\n.end\n.foo", "line 4: unknown directive: .foo"),
    (".verbatim\n.end\n.end", "line 3: nothing to end"),
])
def test_wrong_text_is_reported(text, message):
    assert error_of(text) == message
