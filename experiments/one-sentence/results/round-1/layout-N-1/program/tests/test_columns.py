import pytest

from helpers import error_of
from render import render


def printed(text, width=21):
    return render(text, width=width).splitlines()


def test_prints_the_example():
    text = ".columns 2\nleft\n.next\nright side\n.end"
    assert printed(text) == ["left        right", "            side"]


@pytest.mark.parametrize("count, width, column", [
    (2, 21, 9), (2, 22, 9), (2, 23, 10), (3, 32, 8), (4, 44, 8),
])
def test_divides_the_room_and_leaves_spare_characters(count, width, column):
    text = f".columns {count}\n" + ".rule\n.next\n" * (count - 1)
    text += ".rule\n.end"
    assert printed(text, width) == ["   ".join(["-" * column] * count)]


def test_shorter_and_empty_columns_are_followed_by_space():
    text = ".columns 3\n.next\na\n.next\n.verbatim\nb\n\nc\n.end\n.end"
    assert printed(text, 30) == [
        " " * 11 + "a" + " " * 10 + "b", "", " " * 22 + "c"]


def test_columns_never_reached_stay_empty():
    assert printed(".columns 4\na\n.end", 50) == ["a"]


@pytest.mark.parametrize("content", ["", ".next\n", "\n.align right\n.next\n"])
def test_a_block_that_prints_nothing_leaves_no_part(content):
    assert printed(f"a\n.columns 2\n{content}.end\nb") == ["a", "", "b"]


def test_empty_verbatim_lines_are_printed():
    text = "a\n.columns 2\n.verbatim\n\n.end\n.end\nb"
    assert printed(text) == ["a", "", "", "", "b"]


def test_each_column_is_laid_out_by_itself():
    text = ".columns 2\n+ a\n\nb\n.next\n+ c\n.end"
    assert printed(text, 25) == ["1. a          1. c", "", "b"]


def test_settings_carry_on_and_are_undone_at_the_end():
    text = (".columns 2\n.align right\n.set x y\na\n.next\n{x}\n.end\n"
            "z")
    assert printed(text) == ["        a           y", "", "z"]
    assert error_of(text + "\n{x}") == "line 9: unknown value: x"


def test_columns_hold_boxes_and_columns_and_stand_in_them():
    text = ".box\n.columns 2\n.box\n.end\n.next\nz\n.end\n.end"
    assert printed(text, 31) == [
        "+" + "-" * 29 + "+",
        "| +----------+   z            |",
        "| +----------+                |",
        "+" + "-" * 29 + "+",
    ]
    nested = (".columns 2\n.columns 2\na\n.next\nb\n.end\n.next\nc\n.end")
    assert printed(nested, 41) == ["a" + " " * 10 + "b" + " " * 10 + "c"]


def test_the_count_may_be_a_value():
    text = ".set n 2\n.columns {n}\na\n.next\nb\n.end"
    assert printed(text) == ["a           b"]


@pytest.mark.parametrize("argument", ["", " 1", " 5", " 02", " two", " 2 3"])
def test_rejects_other_counts(argument):
    assert error_of(f".columns{argument}") == (
        "line 1: bad argument: .columns")


@pytest.mark.parametrize("text, message", [
    (".next", "line 1: no columns here"),
    (".next x", "line 1: bad argument: .next"),
    (".columns 2\n.box\n.next", "line 3: no columns here"),
    (".columns 2\n.end\n.next", "line 3: no columns here"),
    (".columns 2\n.next\n.next", "line 3: too many columns"),
    (".columns 3\n.next\n.next\n.next", "line 4: too many columns"),
    (".columns 2\n.next", "line 1: not closed: .columns"),
])
def test_reports_errors(text, message):
    assert error_of(text) == message


@pytest.mark.parametrize("count, width", [(2, 19), (3, 30), (4, 41)])
def test_a_column_may_be_8_wide_but_not_narrower(count, width):
    text = f".columns {count}\n.end"
    assert render(text, width=width) == ""
    assert error_of(text, width=width - 1) == "line 1: too narrow"
