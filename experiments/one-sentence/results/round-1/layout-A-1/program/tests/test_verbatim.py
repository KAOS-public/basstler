import pytest

from test_boxes import EDGE, assert_error, narrow, row
from test_render import render


def verbatim(*lines):
    return "\n".join([".verbatim", *lines, ".end"])


def test_example():
    text = verbatim("if x:", "    .rule")
    assert render(text) == "if x:\n    .rule\n"


def test_spaces_and_blank_lines_are_kept():
    lines = ["", "  a   b", "", "", "    c", ""]
    assert render(verbatim(*lines)) == "".join(f"{line}\n" for line in lines)


@pytest.mark.parametrize(
    "written, printed",
    [
        ("a  \t ", "a"),
        (" \t ", ""),
        ("\ta", "    a"),
        (" \ta\t\tb\t", "     a        b"),
    ],
)
def test_blanks_at_the_end_are_dropped_and_tabs_widened(written, printed):
    assert render(verbatim(written)) == f"{printed}\n"


@pytest.mark.parametrize(
    "line",
    ["# Title", "- item", "+ item", ".verbatim", ".box", ".foo", ".rule x",
     ".align right", " .end", "\t.end", ".end x", ".ending", ".End", "..end"],
)
def test_nothing_inside_has_a_meaning(line):
    printed = line.replace("\t", "    ")
    assert render(verbatim(line)) == f"{printed}\n"


@pytest.mark.parametrize("end", [".end", ".end  \t ", ".end\r"])
def test_end_line_may_have_blanks_after_it(end):
    assert render(f".verbatim\na\n{end}\nb") == "a\n\nb\n"


def test_long_lines_are_not_filled_or_cut():
    long, longer = "a " * 30 + "b", "c" * 250
    printed = render(verbatim(long, longer), "--width", "20")
    assert printed == f"{long}\n{longer}\n"


@pytest.mark.parametrize("alignment", ["right", "center", "justify"])
def test_alignment_does_not_move_the_lines(alignment):
    text = f".align {alignment}\n" + verbatim("a b", "c")
    assert render(text) == "a b\nc\n"


@pytest.mark.parametrize("before", ["a", "- a", "+ a", "# a"])
def test_block_is_one_part_set_apart(before):
    printed = render(f"{before}\n{verbatim('x', 'y')}\nb").splitlines()
    assert printed[-5:] == ["", "x", "y", "", "b"]


def test_numbering_starts_again_after_the_block():
    text = f"+ a\n{verbatim('x')}\n+ b"
    assert render(text) == "1. a\n\nx\n\n1. b\n"


def test_block_without_lines_prints_nothing():
    assert render(verbatim()) == ""
    assert render(f"a\n{verbatim()}\nb") == "a\n\nb\n"


def test_block_of_one_blank_line_is_a_part():
    assert render(verbatim("")) == "\n"
    assert render(f"a\n{verbatim('')}\nb") == "a\n\n\n\nb\n"


def test_in_a_box():
    text = f".box\n{verbatim('', ' x  y', '')}\n.end"
    assert narrow(text) == [EDGE, row(""), row(" x  y"), row(""), EDGE]


def test_empty_block_leaves_a_box_empty():
    assert narrow(f".box\n{verbatim()}\n.end") == [EDGE, EDGE]


def test_long_line_in_a_box_is_kept_whole():
    line = "a" * 17
    assert narrow(f".box\n{verbatim(line)}\n.end") == [EDGE, row(line), EDGE]


@pytest.mark.parametrize(
    "text, message",
    [
        (".verbatim x", "line 1: bad argument: .verbatim"),
        ("a\n.verbatim\nb", "line 2: not closed: .verbatim"),
        (".verbatim\n .end", "line 1: not closed: .verbatim"),
        (".box\n.verbatim\n.end", "line 1: not closed: .box"),
        (".box\n.verbatim", "line 2: not closed: .verbatim"),
        (".verbatim\n.end\n.end", "line 3: nothing to end"),
        (".verbatim\n.foo\n.end\n.foo", "line 4: unknown directive: .foo"),
    ],
)
def test_errors(text, message):
    assert_error(text, message)
