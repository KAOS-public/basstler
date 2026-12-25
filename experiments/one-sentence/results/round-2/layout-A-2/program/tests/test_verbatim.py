import subprocess
import sys
from pathlib import Path

import pytest

from directives import TextError
from layout import render

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def assert_error(text, message):
    with pytest.raises(TextError) as error:
        render(text, 20)
    assert str(error.value) == message


def test_example():
    assert render(".verbatim\nif x:\n    .rule\n.end") == [
        "if x:", "    .rule"]


def test_spaces_and_blank_lines_are_kept():
    text = ".verbatim\n\n  a   b\n\n\n c\n\n.end"
    assert render(text) == ["", "  a   b", "", "", " c", ""]


def test_command_prints_first_and_last_empty_lines():
    result = subprocess.run(
        [sys.executable, str(MAIN), "render"],
        input=".verbatim\r\n\r\nx\r\n\r\n.end\r\n", capture_output=True,
        text=True,
    )
    assert (result.returncode, result.stdout) == (0, "\nx\n\n")


def test_end_blanks_are_dropped_and_tabs_become_four_spaces():
    text = ".verbatim\n\ta\tb \t \n \t \nab\tc\n.end"
    assert render(text) == ["    a    b", "", "ab    c"]


@pytest.mark.parametrize("line", [
    "# Title", "- item", "+ item", ".box", ".verbatim", ".align right",
    ".foo", " .end", "\t.end", ".end x", ".ending", ".End", ".end.",
])
def test_nothing_inside_has_a_meaning(line):
    assert render(f".verbatim\n{line}\n.end") == [
        line.replace("\t", "    ")]


@pytest.mark.parametrize("end", [".end", ".end  ", ".end \t "])
def test_blanks_may_follow_the_end(end):
    assert render(f".verbatim \t\na\n{end}\nb") == ["a", "", "b"]


def test_long_line_stays_one_line():
    line = "word " * 10 + "end"
    assert render(f".verbatim\n{line}\n.end", 20) == [line]


def test_block_is_one_part_between_others():
    text = "a\n.verbatim\nb\nc\n.end\n.verbatim\nd\n.end\ne"
    assert render(text) == ["a", "", "b", "c", "", "d", "", "e"]


def test_block_without_lines_prints_nothing():
    assert render("a\n.verbatim\n.end\nb") == ["a", "", "b"]
    assert render(".verbatim\n.end") == []


def test_block_of_one_blank_line_prints_it():
    assert render("a\n.verbatim\n\n.end\nb") == ["a", "", "", "", "b"]


def test_alignment_does_not_move_the_lines():
    assert render(".align right\n.verbatim\na\n.end", 20) == ["a"]


def test_inside_a_box():
    assert render(".box\n.verbatim\n\n a\n.end\n.end", 12) == [
        "+----------+",
        "|          |",
        "|  a       |",
        "+----------+",
    ]


@pytest.mark.parametrize("text, message", [
    (".verbatim x\n.end", "line 1: bad argument: .verbatim"),
    ("a\n.verbatim\nb", "line 2: not closed: .verbatim"),
    (".box\n.verbatim\n.end", "line 1: not closed: .box"),
    (".verbatim\n.end\n.end", "line 3: nothing to end"),
    (".verbatim\n.foo\n.end\n.foo", "line 4: unknown directive: .foo"),
])
def test_errors(text, message):
    assert_error(text, message)
