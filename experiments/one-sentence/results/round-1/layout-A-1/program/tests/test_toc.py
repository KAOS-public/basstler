import pytest

from test_boxes import EDGE, assert_error, narrow, row
from test_render import render


def test_example():
    text = ".toc\n# Start\n## First steps"
    assert render(text) == (
        "Start\n  First steps\n\nStart\n=====\n\nFirst steps\n-----------\n"
    )


def toc_of(text, *options):
    """Return the lines of the list that stands at the start of the text."""
    return render(text, *options).split("\n\n")[0].splitlines()


def test_headings_before_and_after_in_input_order():
    text = "### c\n\n.toc\n\n# a\n## b"
    assert render(text).split("\n\n")[1] == "    c\na\n  b"


@pytest.mark.parametrize(
    "argument, listed",
    [
        ("", ["a", "  b", "    c"]),
        (" 1", ["a"]),
        (" 2", ["a", "  b"]),
        (" 3", ["a", "  b", "    c"]),
        (" \t2 ", ["a", "  b"]),
    ],
)
def test_levels(argument, listed):
    assert toc_of(f".toc{argument}\n# a\n## b\n### c") == listed


@pytest.mark.parametrize("argument", ["0", "4", "01", "1 2", "a"])
def test_bad_argument(argument):
    assert_error(f".toc {argument}", "line 1: bad argument: .toc")


@pytest.mark.parametrize("text", [".toc", ".toc 1\n## b"])
def test_nothing_to_list_prints_nothing(text):
    assert render(f"x\n{text.splitlines()[0]}\ny") == "x\n\ny\n"


def test_headings_inside_blocks():
    text = (
        ".toc\n.box\n# a\n.end\n.columns 2\n## b\n.box\n## c\n.end\n"
        ".next\n# d\n.end"
    )
    assert toc_of(text) == ["a", "  b", "  c", "d"]


@pytest.mark.parametrize("block", [".verbatim", ".table"])
def test_lines_taken_as_text_are_no_headings(block):
    assert render(f".toc\n{block}\n# a\n.end").startswith("# a\n")


def test_full_title_of_a_heading_printed_narrower():
    title = "a title longer than a column"
    text = f".toc\n.columns 2\n# {title}\n.end"
    assert toc_of(text, "--width", "40") == [title]


def test_line_is_shortened_to_the_room_of_the_list():
    text = f".toc\n## {'a' * 30}"
    assert toc_of(text, "--width", "20") == ["  " + "a" * 15 + "..."]


def test_list_in_a_box():
    text = ".box\n.toc\n.end\n## b"
    assert narrow(text)[:3] == [EDGE, row("  b"), EDGE]


def test_values_hold_where_the_heading_stands():
    text = ".toc\n.set a one\n# {a}\n.set a two\n# {a}"
    assert toc_of(text) == ["one", "two"]


def test_toc_ends_a_paragraph():
    assert render("one\n.toc\ntwo\n# h").startswith("one\n\nh\n\ntwo\n")
