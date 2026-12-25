import pytest

from test_boxes import box, narrow
from test_render import rendered


def verbatim(*lines):
    return "\n".join([".verbatim", *lines, ".end"])


def test_example():
    assert rendered(verbatim("if x:", "    .rule")) == "if x:\n    .rule\n"


def test_spaces_and_blank_lines_are_kept():
    text = verbatim("", "  a   b", "   ", "", "c", "")
    assert rendered(text) == "\n  a   b\n\n\nc\n\n"


def test_trailing_blanks_go_first_then_tabs_become_spaces():
    text = verbatim("\ta\tb \t ", "\t\t")
    assert rendered(text) == "    a    b\n\n"


def test_nothing_inside_has_a_meaning():
    lines = ["# h", "- a", "+ b", ".foo", ".box", ".verbatim",
             ".align right", " .end", ".end x", ".ending", ".END"]
    assert rendered(verbatim(*lines)) == "\n".join(lines) + "\n"


def test_end_may_be_followed_by_blanks():
    assert rendered(".verbatim \t\na\n.end \t \nb") == "a\n\nb\n"


@pytest.mark.parametrize("line, printed", [
    ("x" * 20, "x" * 20),
    ("x" * 21, "x" * 17 + "..."),
    ("\t" * 5 + "x", " " * 17 + "..."),
    ("x" * 20 + "   ", "x" * 20),
])
def test_long_line_is_shortened(line, printed):
    assert narrow(verbatim(line)).stdout == printed + "\n"


def test_block_is_one_part():
    text = "a\n" + verbatim("b") + "\n" + verbatim("c") + "\nd"
    assert rendered(text) == "a\n\nb\n\nc\n\nd\n"


def test_block_without_lines_prints_nothing():
    assert rendered(verbatim()) == ""
    assert rendered("a\n" + verbatim() + "\nb") == "a\n\nb\n"


def test_block_of_one_blank_line():
    assert rendered(verbatim("")) == "\n"


def test_list_ends_at_the_block():
    text = "+ a\n" + verbatim("x") + "\n+ b"
    assert rendered(text) == "1. a\n\nx\n\n1. b\n"


def test_in_a_box():
    text = ".box\n" + verbatim("", "  .end x", "y" * 17) + "\n.end"
    assert narrow(text).stdout == box("", "  .end x", "y" * 13 + "...")


def test_alignment_does_not_apply_and_stays():
    text = ".align right\n" + verbatim("a") + "\nb"
    assert narrow(text).stdout == "a\n\n" + " " * 19 + "b\n"


@pytest.mark.parametrize("text, error", [
    (".verbatim x", "line 1: bad argument: .verbatim"),
    (".verbatim x\n.foo", "line 1: bad argument: .verbatim"),
    ("a\n.verbatim\n.foo", "line 2: not closed: .verbatim"),
    (".verbatim\n.end x", "line 1: not closed: .verbatim"),
    (".box\n.verbatim\n.end", "line 1: not closed: .box"),
    (verbatim() + "\n.end", "line 3: nothing to end"),
    (verbatim(".foo") + "\n.foo", "line 4: unknown directive: .foo"),
])
def test_error(text, error):
    result = narrow(text)
    assert result.returncode == 1
    assert result.stdout == error + "\n"
