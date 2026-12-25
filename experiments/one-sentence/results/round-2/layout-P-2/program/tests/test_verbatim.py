import pytest

from render import render
from test_boxes import boxed, edge
from test_directives import assert_text_error
from test_render import run


def verbatim(*lines):
    return "".join(line + "\n" for line in [".verbatim", *lines, ".end"])


def test_example():
    result = run(["render"], verbatim("if x:", "    .rule"))
    assert (result.returncode, result.stdout) == (0, b"if x:\n    .rule\n")


@pytest.mark.parametrize("line, printed", [
    ("  two  spaces   between", "  two  spaces   between"),
    ("end blanks \t ", "end blanks"),
    ("\ta\tb\t", "    a    b"),
    ("ab\tc", "ab    c"),
    ("crlf\r", "crlf"),
    ("x" * 100, "x" * 100),
])
def test_line_is_printed_as_written(line, printed):
    assert render(verbatim(line), 20) == printed + "\n"


@pytest.mark.parametrize("line", [
    "# Title", "- item", "+ item", ".rule", ".foo", ".box", ".verbatim",
    ".align up", " .end", "\t.end", ".end x", ".ending", ".END",
])
def test_nothing_inside_has_a_meaning(line):
    printed = line.replace("\t", "    ")
    assert render(verbatim(line)) == printed + "\n"


def test_blank_lines_are_kept():
    text = verbatim("", " \t", "a", "", "", "b", "")
    assert render(text) == "\n\na\n\n\nb\n\n"


@pytest.mark.parametrize("closing", [".end", ".end  ", ".end\t", ".end\r"])
def test_end_may_have_blanks_after_it(closing):
    assert render(f".verbatim\na\n{closing}\nb") == "a\n\nb\n"


def test_empty_block_prints_nothing():
    assert render(verbatim()) == ""
    assert render("a\n" + verbatim() + "b") == "a\n\nb\n"


def test_block_of_one_blank_line():
    assert render(verbatim("")) == "\n"


def test_block_is_one_part_between_others():
    text = "a\n" + verbatim("v", "w") + verbatim("z") + "- i"
    assert render(text) == "a\n\nv\nw\n\nz\n\n- i\n"


def test_alignment_does_not_apply_but_stays():
    text = ".align right\n" + verbatim("v") + "p"
    assert render(text, 20) == "v\n\n" + " " * 19 + "p\n"


def test_inside_box():
    text = ".box\n" + verbatim("  a", "", ".end x") + ".end"
    assert render(text, 20) == boxed(["  a", "", ".end x"])


def test_wide_line_in_box_is_kept_whole():
    text = ".box\n" + verbatim("x" * 30) + ".end"
    assert render(text, 20) == f"{edge(20)}\n| {'x' * 30} |\n{edge(20)}\n"


@pytest.mark.parametrize("text, message", [
    (".verbatim x\n.end", "line 1: bad argument: .verbatim"),
    ("a\n.verbatim\nb\n", "line 2: not closed: .verbatim"),
    (".box\n.verbatim\n.end", "line 1: not closed: .box"),
    (".verbatim\n.foo\n.end\n.end", "line 4: nothing to end"),
    (".verbatim\n\n.end\n.foo", "line 4: unknown directive: .foo"),
])
def test_errors(text, message):
    assert_text_error(text, message)
