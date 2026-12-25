import pytest

from render import render
from test_boxes import boxed, edge
from test_columns import columns
from test_directives import assert_text_error
from test_render import run

THREE_LEVELS = "# a\n## b\n### c\n# d"
HEADINGS = "a\n=\n\nb\n-\n\nc\n\nd\n=\n"


def test_example():
    result = run(["render"], ".toc\n# Start\n## First steps\n")
    printed = (
        b"Start\n  First steps\n\nStart\n=====\n\n"
        b"First steps\n-----------\n"
    )
    assert (result.returncode, result.stdout) == (0, printed)


@pytest.mark.parametrize("argument, listed", [
    ("", "a\n  b\n    c\nd\n"),
    (" 1", "a\nd\n"),
    (" 2", "a\n  b\nd\n"),
    (" 3", "a\n  b\n    c\nd\n"),
    ("\t2 \r", "a\n  b\nd\n"),
])
def test_levels(argument, listed):
    text = f".toc{argument}\n{THREE_LEVELS}"
    assert render(text) == f"{listed}\n{HEADINGS}"


def test_headings_before_and_after():
    assert render("### a\n.toc\n### b") == "a\n\n    a\n    b\n\nb\n"


def test_each_toc_lists_everything():
    assert render(".toc\n# a\n.toc 1") == "a\n\na\n=\n\na\n"


@pytest.mark.parametrize("text, printed", [
    (".toc", ""),
    ("a\n.toc\nb", "a\n\nb\n"),
    (".toc 1\n## x", "x\n-\n"),
    (".toc\n#### x", "#### x\n"),
])
def test_nothing_to_list_prints_nothing(text, printed):
    assert render(text) == printed


def test_toc_ends_paragraph():
    assert render("a\n.toc\nb") == "a\n\nb\n"


def test_headings_in_blocks_in_order_of_input():
    text = (
        ".toc\n.box\n# a\n.box\n## b\n.end\n.end\n"
        + columns(2, "# c", "## d") + "\n# e"
    )
    listed = "a\n  b\nc\n  d\ne\n\n"
    assert render(text).startswith(listed)


def test_lines_in_verbatim_and_table_are_no_headings():
    text = ".toc\n.verbatim\n# a\n.end\n.table\n# b\n.end"
    assert render(text) == "# a\n\n# b\n---\n"


def test_toc_in_verbatim_and_table_is_text():
    text = ".verbatim\n.toc\n.end\n.table\n.toc\n.end\n### h"
    assert render(text) == ".toc\n\n.toc\n----\n\nh\n"


def test_values_are_those_at_the_heading():
    text = (
        ".set v one\n.toc\n# {v}\n.set v two\n### {v}\n"
        ".box\n.set v in\n# {v}\n.end"
    )
    assert render(text).startswith("one\n    two\nin\n\n")


def test_heading_and_toc_from_values():
    text = ".set h # T\n.set t .toc\n{t}\n{h}"
    assert render(text) == "T\n\nT\n=\n"


def test_argument_can_be_a_value():
    assert render(".set n 1\n.toc {n}\n# a\n## b").startswith("a\n\na\n")


def test_full_title_counts_though_heading_is_shortened():
    title = "x" * 30
    text = f".toc\n.box\n# {title}\n.end"
    assert render(text, 40).startswith(f"{'x' * 30}\n\n")
    assert render(f".toc\n.box\n# {'y' * 18}\n.end", 20).startswith("y" * 18)


@pytest.mark.parametrize("level, line", [
    ("#", "x" * 17 + "..."),
    ("##", "  " + "x" * 15 + "..."),
    ("###", "    " + "x" * 13 + "..."),
])
def test_line_is_shortened_to_the_width(level, line):
    assert render(f".toc\n{level} " + "x" * 30, 20).split("\n")[0] == line


def test_toc_in_box_is_shortened_to_its_room():
    text = ".box\n.toc\n.end\n## " + "x" * 15
    assert render(text, 20).startswith(boxed(["  " + "x" * 11 + "..."]))


def test_toc_is_not_aligned():
    assert render(".align right\n.toc\n## a", 20) == "  a\n\na\n-\n"


def test_toc_in_narrowest_place():
    text = ".box\n.box\n.box\n.toc\n.end\n.end\n.end\n### abcdefgh"
    assert "| | |     a... | | |\n" in render(text, 20)


def test_empty_toc_in_box():
    assert render(".box\n.toc\n.end", 20) == f"{edge(20)}\n" * 2


@pytest.mark.parametrize("argument", ["0", "4", "01", "1 2", "a", "-1"])
def test_bad_argument(argument):
    assert_text_error(f"# a\n.toc {argument}", "line 2: bad argument: .toc")


@pytest.mark.parametrize("text, message", [
    (".toc\n.foo", "line 2: unknown directive: .foo"),
    (".toc\n.box\n# a", "line 2: not closed: .box"),
])
def test_later_errors(text, message):
    assert_text_error(text, message)
