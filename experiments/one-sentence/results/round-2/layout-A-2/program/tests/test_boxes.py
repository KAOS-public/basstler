import subprocess
import sys
from pathlib import Path

import pytest

from directives import TextError
from layout import render

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def boxed(*lines, width=20):
    """Return the lines of a box without title around the given lines."""
    edge = "+" + "-" * (width - 2) + "+"
    return [edge, *(f"| {line:<{width - 4}} |" for line in lines), edge]


def assert_error(text, message, width=20):
    with pytest.raises(TextError) as error:
        render(text, width)
    assert str(error.value) == message


def test_example():
    assert render(".box Title\ntext\n.end", 20) == [
        "+- Title ----------+",
        "| text             |",
        "+------------------+",
    ]


@pytest.mark.parametrize("start", [".box", ".box  \t "])
def test_empty_box_without_title_is_two_equal_lines(start):
    assert render(f"{start}\n\n.end", 20) == boxed()


def test_title_words_are_separated_by_one_space():
    assert render(".box  a \t b \n.end", 12)[0] == "+- a b ----+"


@pytest.mark.parametrize("title, top", [
    ("a" * 14, "+- " + "a" * 14 + " -+"),
    ("a" * 15, "+- " + "a" * 15 + " +"),
    ("a" * 16, "+- " + "a" * 12 + "... +"),
])
def test_title_room_is_the_box_less_five(title, top):
    assert render(f".box {title}\n.end", 20)[0] == top


def test_content_is_laid_out_four_narrower():
    text = ".box\n# " + "h" * 20 + "\n.rule\n" + "x" * 17 + "\n- i\n.end"
    assert render(text, 20) == boxed(
        "h" * 13 + "...", "=" * 16, "", "-" * 16, "", "x" * 15 + "-", "xx", "",
        "- i")


def test_box_is_a_part_of_its_own():
    assert render("a\n.box\nb\n.end\nc", 20) == [
        "a", "", *boxed("b"), "", "c"]


def test_boxes_in_boxes():
    text = ".box\n.box\nin\n.end\n.box\n.end\n.end"
    assert render(text, 20) == boxed(
        *boxed("in", width=16), "", *boxed(width=16))


def test_settings_go_into_a_block_and_changes_end_with_it():
    text = (".align right\n.box\na\n.align center\n.box\nb\n.end\n.align left\n"
            ".end\nc")
    assert render(text, 20) == [
        *boxed(" " * 15 + "a", "", *boxed(" " * 5 + "b", width=16)),
        "", " " * 19 + "c"]


def test_setting_of_a_block_is_undone_at_its_end():
    text = ".box\n.align right\n.box\n.align left\n.end\nb\n.end\nc"
    assert render(text, 20) == [
        *boxed(*boxed(width=16), "", " " * 15 + "b"), "", "c"]


@pytest.mark.parametrize("text, message", [
    (".end", "line 1: nothing to end"),
    ("a\n\n.box\n.end\n.end", "line 5: nothing to end"),
    ("a\n.box", "line 2: not closed: .box"),
    (".box\n.box\n.end", "line 1: not closed: .box"),
    (".box\n.box\ntext", "line 2: not closed: .box"),
    (".box\n.end x", "line 2: bad argument: .end"),
    (".box\n.foo", "line 2: unknown directive: .foo"),
])
def test_errors(text, message):
    assert_error(text, message)


def test_narrowest_box():
    assert render(".box\nabcdefghi\n.end", 12) == boxed(
        "abcdefg-", "hi", width=12)


@pytest.mark.parametrize("text, width, line", [
    ("a\n.box\n.foo", 11, 2),
    (".box\n.box\n.box\n.foo", 19, 3),
])
def test_box_too_narrow_at_its_first_line(text, width, line):
    # At width 19 the second box leaves 11 characters, the third only 7.
    assert_error(text, f"line {line}: too narrow", width)


@pytest.mark.parametrize("indent, width", [("", 10), ("  ", 12),
                                           ("    ", 14)])
def test_item_needs_eight_characters(indent, width):
    text = f"p\n{indent}- x"
    assert render(text, width)[-1] == f"{indent}- x"
    assert_error(text, "line 2: too narrow", width - 1)


def test_item_in_a_box_is_checked_before_later_lines():
    text = ".box\n- a\n    - b\nmore\n.foo"
    assert_error(text, "line 3: too narrow", 17)


def test_command_prints_only_the_error():
    result = subprocess.run(
        [sys.executable, str(MAIN), "render", "--width", "20"],
        input="a\n.box\nb", capture_output=True, text=True,
    )
    assert (result.returncode, result.stdout) == (
        1, "line 2: not closed: .box\n")
