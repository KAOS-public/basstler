import pytest

from errors import TextError
from render import render


def boxed(text, width=20):
    return render(text, width=width).splitlines()


def error_of(text, width=20):
    with pytest.raises(TextError) as caught:
        render(text, width=width)
    return str(caught.value)


def side(text, width=20):
    return f"| {text.ljust(width - 4)} |"


BORDER = "+" + "-" * 18 + "+"


def test_draws_the_example():
    assert boxed(".box Title\ntext\n.end") == [
        "+- Title ----------+", side("text"), BORDER]


@pytest.mark.parametrize("width", [20, 60, 200])
def test_an_empty_box_is_two_equal_lines(width):
    border = "+" + "-" * (width - 2) + "+"
    assert boxed(".box\n\n.align right\n.end", width) == [border, border]


@pytest.mark.parametrize("title, top", [
    (" \t a  \t b ", "+- a b ------------+"),
    (" " + "x" * 14, "+- " + "x" * 14 + " -+"),
    (" " + "x" * 15, "+- " + "x" * 15 + " +"),
    (" " + "x" * 16, "+- " + "x" * 12 + "... +"),
])
def test_draws_the_title(title, top):
    assert boxed(f".box{title}\n.end")[0] == top


def test_lays_out_the_content_four_characters_narrower():
    text = ".box\n# " + "h" * 17 + "\n.rule\n- " + "i" * 15 + "\n.end"
    assert boxed(text) == [
        BORDER,
        side("h" * 13 + "..."), side("=" * 16), side(""),
        side("-" * 16), side(""),
        side("- " + "i" * 13 + "-"), side("  ii"),
        BORDER,
    ]


def test_a_box_is_a_part_and_ends_a_paragraph_and_a_list():
    assert boxed("a\n.box\n- b\n.end\n- c") == [
        "a", "", BORDER, side("- b"), BORDER, "", "- c"]


def test_boxes_nest():
    assert boxed(".box\n.box in\nx\n.end\ny\n.end") == [
        BORDER,
        side("+- in ---------+"), side("| x            |"),
        side("+--------------+"), side(""), side("y"),
        BORDER,
    ]


def test_settings_are_taken_over_and_undone_at_the_end():
    text = ".align right\n.box\na\n.align center\nb\n.end\nc"
    assert boxed(text) == [
        BORDER,
        side(" " * 15 + "a"), side(""), side(" " * 7 + "b"),
        BORDER, "", " " * 19 + "c",
    ]


@pytest.mark.parametrize("text, message", [
    (".end", "line 1: nothing to end"),
    (".box\n.end\n.end", "line 3: nothing to end"),
    (".end x", "line 1: bad argument: .end"),
    (".box\n.end x", "line 2: bad argument: .end"),
    ("a\n.box T\nb", "line 2: not closed: .box"),
    (".box\n.box\n.box\n.end", "line 1: not closed: .box"),
    (".box\n.end\n.box", "line 3: not closed: .box"),
    (".box\n.foo", "line 2: unknown directive: .foo"),
])
def test_reports_errors(text, message):
    assert error_of(text) == message


def test_a_box_may_leave_8_characters_but_not_fewer():
    assert len(boxed(".box\n" * 3 + ".end\n" * 3)) == 6
    assert error_of(".box\n" * 3 + ".end\n" * 3, width=19) == (
        "line 3: too narrow")


def test_too_narrow_comes_when_the_line_is_read():
    assert error_of(".box\n.box\n.box\n.box\n.foo") == (
        "line 4: too narrow")


@pytest.mark.parametrize("indent, width", [("", 22), ("  ", 24), ("    ", 26)])
def test_an_item_may_leave_8_characters_but_not_fewer(indent, width):
    text = f".box\n.box\n.box\n{indent}- a\n.end\n.end\n.end"
    assert render(text, width=width)
    assert error_of(text, width=width - 1) == "line 4: too narrow"


def test_names_the_first_line_of_the_narrow_item():
    text = ".box\n.box\ntext\n- a\n    - b\nmore\n.foo"
    assert error_of(text) == "line 5: too narrow"
