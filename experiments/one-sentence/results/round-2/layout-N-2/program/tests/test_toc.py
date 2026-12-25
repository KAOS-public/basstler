import pytest

from test_boxes import box, narrow
from test_render import rendered, run

THREE_LEVELS = "# a\n## b\n### c"
PRINTED_LEVELS = "a\n=\n\nb\n-\n\nc\n"


def test_example():
    text = ".toc\n# Start\n## First steps\n"
    assert rendered(text) == (
        "Start\n  First steps\n\nStart\n=====\n\nFirst steps\n-----------\n"
    )


@pytest.mark.parametrize("directive, listed", [
    (".toc", "a\n  b\n    c\n"),
    (".toc 1", "a\n"),
    (".toc \t2 ", "a\n  b\n"),
    (".toc 3", "a\n  b\n    c\n"),
])
def test_levels(directive, listed):
    text = f"{THREE_LEVELS}\n{directive}"
    assert rendered(text) == f"{PRINTED_LEVELS}\n{listed}"


@pytest.mark.parametrize("text, printed", [
    (".toc", ""),
    ("a\n.toc\nb", "a\n\nb\n"),
    (".toc 2\n### c", "c\n"),
])
def test_nothing_to_list(text, printed):
    assert rendered(text) == printed


def test_headings_in_blocks_are_listed_in_input_order():
    text = (".toc\n.box\n# a\n.end\n.columns 2\n## b\n.next\n.box\n# c\n.end\n"
            ".end\n### d")
    assert rendered(text).startswith("a\n  b\nc\n    d\n\n+")


def test_lines_that_are_no_headings_are_not_listed():
    text = ".toc\n.verbatim\n# a\n.end\n.table\n# b\n.end\n#### c"
    assert rendered(text) == "# a\n\n# b\n---\n\n#### c\n"


def test_each_toc_lists_all_headings():
    assert rendered(".toc\n### a\n.toc") == "    a\n\na\n\n    a\n"


def test_title_has_the_values_of_its_line():
    text = ".toc\n.set v x\n# {v}\n.set v y\n## {v}"
    assert rendered(text).startswith("x\n  y\n\n")


def test_full_title_of_a_heading_in_a_narrow_place():
    title = "abcdefghij klmnop"
    result = narrow(f".toc\n.columns 2\n# {title}\n.end")
    assert result.stdout == f"{title}\n\nabcde...\n========\n"


def test_long_line_is_shortened_to_the_room_of_the_toc():
    text = f"## {'x' * 30}\n.toc"
    result = run(text, "render", "--width", "20")
    assert result.stdout.endswith("\n\n  " + "x" * 15 + "...\n")


def test_toc_in_a_box():
    result = narrow(".box\n.toc\n.end\n### " + "y" * 20)
    assert result.stdout == box("    " + "y" * 9 + "...") + "\n" + "y" * 20 + "\n"


def test_empty_toc_leaves_a_box_empty():
    assert narrow(".box\n.toc\n.end").stdout == box()


@pytest.mark.parametrize("argument", ["0", "4", "01", "1 2", "all"])
def test_bad_argument(argument):
    result = narrow(f"# a\n.toc {argument}")
    assert result.returncode == 1
    assert result.stdout == "line 2: bad argument: .toc\n"
