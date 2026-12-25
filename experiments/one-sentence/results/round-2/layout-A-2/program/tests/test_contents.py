import pytest

from layout import render
from test_boxes import assert_error, boxed


def test_example():
    assert render(".toc\n# Start\n## First steps") == [
        "Start", "  First steps", "",
        "Start", "=====", "",
        "First steps", "-----------",
    ]


def test_headings_before_and_after_in_input_order():
    text = "### c\n.toc\n#  a \t b \n## d"
    assert render(text)[2:5] == ["    c", "a b", "  d"]


@pytest.mark.parametrize("argument, listed", [
    ("1", ["a"]),
    ("2", ["a", "  b"]),
    ("3", ["a", "  b", "    c"]),
    ("", ["a", "  b", "    c"]),
])
def test_deepest_level(argument, listed):
    text = f".verbatim\n.end\n.toc {argument}\n.box\n# a\n## b\n### c\n.end"
    printed = render(text)
    assert printed[:printed.index("")] == listed


@pytest.mark.parametrize("argument", ["0", "4", "01", "x", "1 2"])
def test_bad_argument(argument):
    assert_error(f".toc {argument}", "line 1: bad argument: .toc")


@pytest.mark.parametrize("text, printed", [
    (".toc", []),
    ("a\n.toc\nb", ["a", "", "b"]),
    ("## b\n.toc 1", ["b", "-"]),
])
def test_nothing_to_list_prints_nothing(text, printed):
    assert render(text) == printed


def test_headings_in_blocks_in_input_order():
    text = (".columns 2\n.box\n# a\n.end\n## b\n.next\n# c\n.end\n.toc")
    assert render(text)[-3:] == ["a", "  b", "c"]


def test_lines_of_verbatim_and_table_are_no_headings():
    text = ".toc\n.verbatim\n# a\n.end\n.table\n# b\n.end"
    assert render(text) == ["# a", "", "# b", "---"]


def test_title_has_the_values_of_its_line():
    text = ".toc\n.set v one\n# {v}\n.set v two\n## {v}\n.set h # three\n{h}"
    assert render(text)[:3] == ["one", "  two", "three"]


def test_title_shortened_in_a_box_is_listed_in_full():
    title = "a" * 18
    printed = render(f".toc\n.box\n# {title}\n.end", 20)
    assert printed[:2] == [title, ""]
    assert printed[3] == f"| {'a' * 13}... |"


def test_line_is_shortened_to_the_room_of_the_list():
    text = ".box\n.toc\n.end\n## " + "a" * 20
    assert render(text, 20)[:3] == boxed("  " + "a" * 11 + "...")


def test_list_may_stand_twice_and_ignores_alignment():
    assert render("# a\n.align right\n.toc\n.toc", 20) == [
        "a", "=", "", "a", "", "a"]


def test_error_after_the_list():
    assert_error(".toc\n# a\n.foo", "line 3: unknown directive: .foo")
