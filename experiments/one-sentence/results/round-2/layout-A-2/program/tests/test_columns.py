import subprocess
import sys
from pathlib import Path

import pytest

from directives import TextError
from layout import render

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def assert_error(text, message, width=40):
    with pytest.raises(TextError) as error:
        render(text, width)
    assert str(error.value) == message


def test_example():
    result = subprocess.run(
        [sys.executable, str(MAIN), "render", "--width", "21"],
        input=".columns 2\nleft\n.next\nright side\n.end\n",
        capture_output=True, text=True,
    )
    assert (result.returncode, result.stdout) == (
        0, "left        right\n            side\n")


@pytest.mark.parametrize("count, width, room", [
    (2, 20, 8), (2, 22, 9), (3, 30, 8), (3, 32, 8), (4, 41, 8), (4, 45, 9),
])
def test_column_width_is_rounded_down(count, width, room):
    text = f".columns {count}\n" + ".next\n".join([".rule\n"] * count) + ".end"
    assert render(text, width) == ["   ".join(["-" * room] * count)]


@pytest.mark.parametrize("count, width", [(2, 19), (3, 30), (4, 41)])
def test_narrowest_columns(count, width):
    text = f"a\n.columns {count}\n.end"
    assert render(text, width) == ["a"]
    assert_error(text, "line 2: too narrow", width - 1)


@pytest.mark.parametrize("argument", ["", " 1", " 5", " 02", " x", " 2 3"])
def test_bad_number_of_columns(argument):
    assert_error(f".columns{argument}\n.end", "line 1: bad argument: .columns")


def test_shorter_columns_are_followed_by_empty_space():
    text = ".columns 3\na\n.next\n.next\nc\n\nd\n.end"
    assert render(text, 30) == [
        "a" + " " * 21 + "c", "", " " * 22 + "d"]


def test_unreached_columns_stay_empty():
    assert render(".columns 4\na\n.end", 41) == ["a"]


@pytest.mark.parametrize("inside", ["", ".next\n", "\n.next\n\n.next\n"])
def test_block_that_prints_nothing(inside):
    assert render(f"a\n.columns 3\n{inside}.end\nb", 30) == ["a", "", "b"]


def test_empty_verbatim_line_is_printed():
    text = ".columns 2\n.next\n.verbatim\n\n.end\n.end"
    assert render(text, 20) == [""]


def test_block_is_a_part_of_its_own():
    assert render("a\n.columns 2\nb\n.end\nc", 20) == [
        "a", "", "b", "", "c"]


def test_settings_carry_on_and_end_with_the_block():
    text = ".columns 2\n.align right\na\n.next\nb\n.end\nc"
    assert render(text, 21) == [
        " " * 8 + "a" + " " * 11 + "b", "", "c"]


def test_columns_may_hold_anything():
    text = (".columns 2\n.box\nx\n.end\n.next\n.columns 2\ny\n.next\nz\n.end\n"
            "+ one\n.end")
    assert render(text, 41) == [
        "+-----------------+   y          z",
        "| x               |",
        "+-----------------+   1. one",
    ]


def test_columns_in_a_box():
    assert render(".box\n.columns 2\na\n.next\nb\n.end\n.end", 23) == [
        "+---------------------+",
        "| a          b        |",
        "+---------------------+",
    ]


def test_long_verbatim_line_is_not_cut():
    text = ".columns 2\n.verbatim\nabcdefghijkl\n.end\n.next\nb\n.end"
    assert render(text, 20) == ["abcdefghijkl   b"]


@pytest.mark.parametrize("text, message", [
    (".next", "line 1: no columns here"),
    (".box\n.next\n.end", "line 2: no columns here"),
    (".columns 2\n.box\n.next\n.end\n.end", "line 3: no columns here"),
    (".columns 2\n.next\n.next\n.end", "line 3: too many columns"),
    (".columns 2\n.next x\n.end", "line 2: bad argument: .next"),
    (".columns 2\n.next", "line 1: not closed: .columns"),
])
def test_errors(text, message):
    assert_error(text, message)
