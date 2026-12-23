import pytest

from directives import Toc, read_directive
from helpers import error_of
from render import render


def toc_of(text, width=60):
    """Return what the .toc on the first line prints in front of the text."""
    without = render(text, width)
    printed = render(f".toc\n{text}", width)
    assert printed.endswith(without)
    return printed.removesuffix(without)


@pytest.mark.parametrize("line, deepest", [
    (".toc", 3), (".toc  ", 3), (".toc 1", 1), (".toc \t2 ", 2), (".toc 3", 3),
])
def test_toc_is_read(line, deepest):
    assert read_directive(line, 1) == Toc(deepest)


@pytest.mark.parametrize("argument", ["0", "4", "01", "+1", "1 2", "x", "²"])
def test_wrong_argument_is_an_error(argument):
    assert error_of(f"\n.toc {argument}") == "line 2: bad argument: .toc"


def test_toc_is_printed_as_in_the_requirement():
    assert render(".toc\n# Start\n## First steps") == (
        "Start\n  First steps\n\n"
        "Start\n=====\n\nFirst steps\n-----------\n"
    )


def test_headings_before_and_after_are_listed_in_order():
    assert render("# A\n.toc\n### C\n## B") == (
        "A\n=\n\nA\n    C\n  B\n\nC\n\nB\n-\n"
    )


@pytest.mark.parametrize("argument, listed", [
    ("1", "A\nD\n"),
    ("2", "A\n  B\nD\n"),
    ("3", "A\n  B\n    C\nD\n"),
    ("", "A\n  B\n    C\nD\n"),
])
def test_argument_limits_the_levels(argument, listed):
    text = f".toc {argument}\n.rule\n# A\n## B\n### C\n# D"
    assert render(text).startswith(listed + "\n---")


@pytest.mark.parametrize("text", [
    ".toc", ".toc\n", ".toc\n.toc 2", ".toc 1\n.set a b",
])
def test_nothing_to_list_prints_nothing(text):
    assert render(text) == ""


def test_empty_toc_leaves_no_empty_line():
    assert render("a\n.toc 1\nb\n## C") == "a\n\nb\n\nC\n-\n"


def test_headings_inside_blocks_are_listed():
    text = (".box\n# A\n.columns 2\n## B\n.box\n### C\n.end\n.next\n# D\n"
            ".end\n.end\n# E")
    assert toc_of(text) == "A\n  B\n    C\nD\nE\n\n"


def test_lines_of_verbatim_text_and_tables_are_no_headings():
    text = ".verbatim\n# A\n.end\n.table\n# B\n.end"
    assert toc_of(text) == ""


def test_full_title_is_listed_for_a_shortened_heading():
    title = "a" * 18
    assert toc_of(f".columns 2\n# {title}\n.end", width=30) == title + "\n\n"


def test_long_line_is_shortened_where_the_toc_stands():
    text = "## " + "a" * 19
    assert toc_of(text, width=20) == "  " + "a" * 15 + "...\n\n"
    assert toc_of("## " + "a" * 18, width=20) == "  " + "a" * 18 + "\n\n"


def test_toc_in_a_box_uses_the_room_of_the_box():
    printed = render(".box\n.toc\n.end\n# abcdefghijklmnopqrst", width=20)
    assert printed.splitlines()[1] == "| abcdefghijklm... |"


def test_toc_can_stand_in_a_column():
    assert render(".columns 2\n.toc\n.next\n# A\n.end", width=21) == (
        "A           A\n            =\n"
    )


def test_titles_have_the_values_of_their_own_lines():
    text = ".set v one\n# {v}\n.set v two\n.toc\n# {v}\n.set v three"
    assert "\n\none\ntwo\n\n" in render(text)


def test_alignment_does_not_move_the_toc():
    assert render(".align right\n.toc\n# A").startswith("A\n\n")


def test_toc_ends_paragraphs_and_lists():
    assert render("+ x\n.toc\n+ y") == "1. x\n\n1. y\n"
