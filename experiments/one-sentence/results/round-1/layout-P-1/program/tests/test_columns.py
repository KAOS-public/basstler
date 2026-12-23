import pytest

from columns import column_lines, split_columns
from helpers import error_of
from render import render


def test_parts_are_split_where_the_next_column_starts():
    parts = [None, ["a"], ["b"], None]
    assert split_columns(parts) == [[], [["a"], ["b"]], []]


def test_shorter_columns_are_followed_by_empty_space():
    assert column_lines([["a"], [], ["b", "c"]], 2) == [
        "a         b",
        "          c",
    ]


def test_columns_are_printed_as_in_the_requirement():
    text = ".columns 2\nleft\n.next\nright side\n.end\n"
    assert render(text, width=21) == "left        right\n            side\n"


@pytest.mark.parametrize("count, width, column_width", [
    (2, 22, 9), (3, 32, 8), (4, 44, 8), (4, 41, 8),
])
def test_room_is_shared_and_rounded_down(count, width, column_width):
    rules = ".rule\n.next\n" * (count - 1) + ".rule\n"
    text = f".columns {count}\n{rules}.end"
    rule = "-" * column_width
    assert render(text, width) == "   ".join([rule] * count) + "\n"


@pytest.mark.parametrize("count, width", [(2, 19), (3, 30), (4, 41)])
def test_column_needs_eight_characters(count, width):
    text = f".columns {count}\n.end"
    assert render(text, width) == ""
    assert error_of(text, width - 1) == "line 1: too narrow"


def test_blocks_and_items_in_a_column_need_room_too():
    assert error_of(".columns 2\n.box\n.end\n.end", 25) == "line 2: too narrow"
    assert error_of(".columns 2\n.next\n- a\n.end", 22) == "line 3: too narrow"


@pytest.mark.parametrize("content", [
    "", ".next\n", ".align right\n.next\n.set a b\n",
])
def test_block_that_prints_nothing_leaves_no_trace(content):
    assert render(f"a\n.columns 3\n{content}.end\nb") == "a\n\nb\n"


def test_columns_that_are_never_reached_stay_empty():
    assert render(".columns 4\na\n.end") == "a\n"


def test_columns_may_be_empty_before_a_filled_one():
    text = ".columns 3\n.next\n.next\nc\n.end"
    assert render(text, width=30) == " " * 22 + "c\n"


def test_column_holds_anything():
    text = (".columns 2\n# Head\n+ one\n.next\n.box\nx\n"
            ".end\n.verbatim\n\n v\n.end\n.end")
    assert render(text, width=27).splitlines() == [
        "Head           +----------+",
        "====           | x        |",
        "               +----------+",
        "1. one",
        "",
        "                v",
    ]


def test_columns_stand_in_a_box_and_in_columns():
    text = ".box\n.columns 2\na\n.next\nb\n.end\n.end"
    assert render(text, width=23).splitlines()[1] == "| a          b        |"
    text = (".columns 2\n.columns 2\na\n.next\nb\n.end\n.next\nc\n.end")
    assert render(text, width=41).splitlines() == [
        "a          b          c",
    ]


def test_long_verbatim_line_pushes_the_next_column_outwards():
    text = ".columns 2\n.verbatim\n" + "x" * 12 + "\n.end\n.next\ny\n.end"
    assert render(text, width=21) == "x" * 12 + "   y\n"


def test_alignment_carries_on_to_the_next_column_and_ends_with_the_block():
    text = ".columns 2\n.align right\na\n.next\nb\n.end\nc"
    assert render(text, width=21) == "        a           b\n\nc\n"


def test_alignment_goes_into_columns():
    text = ".align right\n.columns 2\na\n.end"
    assert render(text, width=21) == "        a\n"


def test_values_carry_on_to_the_next_column():
    text = ".columns 2\n.set a b\n.next\n{a}\n.end\n{a}"
    assert render(text, width=21) == " " * 12 + "b\n\nb\n"


def test_next_ends_lists_so_that_numbers_start_anew():
    text = ".columns 2\n+ a\n.next\n+ b\n.end"
    assert render(text, width=25) == "1. a          1. b\n"


def test_next_in_verbatim_text_has_no_meaning():
    text = ".columns 2\n.verbatim\n.next\n.end\n.end"
    assert render(text) == ".next\n"


@pytest.mark.parametrize("text, message", [
    (".next", "line 1: no columns here"),
    (".box\n.next\n.end", "line 2: no columns here"),
    (".columns 2\n.box\n.next", "line 3: no columns here"),
    (".columns 2\n.end\n.next", "line 3: no columns here"),
    (".columns 2\n.next\n.next", "line 3: too many columns"),
    (".columns 4\n" + ".next\n" * 4, "line 5: too many columns"),
    (".columns 2\n.next\n.columns 2\n.next\n.end\n.next",
     "line 6: too many columns"),
    (".columns 2\n.next 2", "line 2: bad argument: .next"),
    (".columns", "line 1: bad argument: .columns"),
    (".columns 1", "line 1: bad argument: .columns"),
    (".columns 5", "line 1: bad argument: .columns"),
    (".columns 02", "line 1: bad argument: .columns"),
    (".columns 2 3", "line 1: bad argument: .columns"),
    ("a\n.columns 2\n.next", "line 2: not closed: .columns"),
])
def test_wrong_text_is_reported(text, message):
    assert error_of(text) == message
