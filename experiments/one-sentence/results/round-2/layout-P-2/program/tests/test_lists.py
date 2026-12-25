import pytest

from render import render
from test_render import run


def test_example():
    result = run(["render"], "- one\ngoes on\n  - two\n")
    assert (result.returncode, result.stdout) == (0, b"- one goes on\n  - two\n")


@pytest.mark.parametrize("indent", ["", "  ", "    "])
def test_levels(indent):
    assert render(f"{indent}- a") == f"{indent}- a\n"


@pytest.mark.parametrize("line", [
    " - a", "   - a", "     - a", "      - a", "\t- a", "  \t- a", "-a",
    "-", "- ", "  - \t", "-\r", "-- a", "* a", "a - b",
])
def test_other_lines_with_dash_are_text(line):
    assert render(f"x\n{line}\ny") == " ".join(["x", *line.split(), "y"]) + "\n"
    expected = " ".join(["-", "x", *line.split()]) + "\n"
    assert render(f"- x\n{line}") == expected


def test_blanks_after_dash_and_between_words_become_one_space():
    assert render("-\t  a \t b  \r\n  c\r\n") == "- a b c\n"


def test_dash_as_a_word_of_an_item_is_kept():
    assert render("- - a\n-  -") == "- - a\n- -\n"


@pytest.mark.parametrize("line", ["    c", "#c", " .rule", "      - c"])
def test_ordinary_text_below_item_belongs_to_it(line):
    assert render(f"- a\n{line}") == " ".join(["-", "a", *line.split()]) + "\n"


def test_levels_follow_in_any_order():
    text = "    - a\n- b\n    - c\n  - d"
    assert render(text) == text + "\n"


def test_item_ends_paragraph_and_list_is_its_own_part():
    assert render("p\nq\n- a\n- b") == "p q\n\n- a\n- b\n"


@pytest.mark.parametrize("between, printed", [
    ("", ""),
    (" \t", ""),
    ("# T", "T\n=\n\n"),
    ("### T", "T\n\n"),
    (".rule", "-" * 60 + "\n\n"),
])
def test_list_ends(between, printed):
    text = f"- a\n{between}\n- b"
    assert render(text) == f"- a\n\n{printed}- b\n"


def test_text_after_blank_line_is_a_paragraph():
    assert render("- a\n\nb") == "- a\n\nb\n"


@pytest.mark.parametrize("indent", ["", "  ", "    "])
def test_item_is_filled_into_the_room_that_is_left(indent):
    room = 20 - len(indent) - 2
    first, second = "a" * 8, "b" * (room - 9)
    marker, under = f"{indent}- ", f"{indent}  "
    fits = f"{marker}{first} {second}\n"
    assert render(f"{indent}- {first} {second}", 20) == fits
    wraps = f"{marker}{first}\n{under}{second}b\n"
    assert render(f"{indent}- {first} {second}b", 20) == wraps


def test_long_word_of_item_is_cut_to_the_room():
    piece = "x" * 13 + "-\n"
    printed = "    - " + piece + "      " + piece + "      xxxx\n"
    assert render("    - " + "x" * 30, 20) == printed


def test_item_follows_width_option():
    result = run(["render", "--width", "20"], "- " + "word " * 5)
    assert result.stdout == b"- word word word\n  word word\n"
