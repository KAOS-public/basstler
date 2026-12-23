import pytest

from errors import TextError
from render import render


def test_prints_the_example():
    assert render("- one\ngoes on\n  - two") == "- one goes on\n  - two\n"


@pytest.mark.parametrize("line, printed", [
    ("- x", "- x"),
    ("  - x", "  - x"),
    ("    - x", "    - x"),
    ("-\t \tx \t y ", "- x y"),
    ("- - x", "- - x"),
    ("- # x", "- # x"),
    ("- .foo", "- .foo"),
])
def test_prints_an_item(line, printed):
    assert render(line) == printed + "\n"


@pytest.mark.parametrize("line", [
    "-", "- ", "  -\t ", "-x", " - x", "   - x", "     - x", "      - x",
    "\t- x", " \t- x", "* x", "a - x",
])
def test_other_lines_are_ordinary_text(line):
    words = " ".join(line.split())
    assert render(f"a\n{line}\nb") == f"a {words} b\n"
    assert render(f"- a\n{line}\nb") == f"- a {words} b\n"


@pytest.mark.parametrize("line", ["goes on", " goes on", "\t      goes on"])
def test_text_below_an_item_belongs_to_it(line):
    assert render(f"  - it\n{line}") == "  - it goes on\n"


def test_any_level_may_follow_any_other():
    text = "    - c\n- a\n    - c\n  - b\n- a"
    assert render(text) == "    - c\n- a\n    - c\n  - b\n- a\n"


def test_item_ends_a_paragraph_and_the_list_is_a_part_of_its_own():
    assert render("text\n- a\n- b") == "text\n\n- a\n- b\n"


@pytest.mark.parametrize("end, printed", [
    ("", ""),
    (" \t", ""),
    ("# H", "H\n=\n\n"),
    (".rule", "-" * 20 + "\n\n"),
])
def test_blank_line_heading_or_directive_ends_the_list(end, printed):
    result = render(f"- a\n{end}\n- b", width=20)
    assert result == f"- a\n\n{printed}- b\n"
    assert render(f"- a\n{end}\nb", width=20) == f"- a\n\n{printed}b\n"


@pytest.mark.parametrize("indent", ["", "  ", "    "])
def test_fills_an_item_into_the_room_that_is_left(indent):
    room = 20 - len(indent) - 2
    first, second = "a" * 5, "b" * (room - 6)
    under = indent + "  "
    text = f"{indent}- {first} {second}"
    assert render(text, width=20) == f"{indent}- {first} {second}\n"
    assert render(text + "b", width=20) == (
        f"{indent}- {first}\n{under}{second}b\n")


def test_cuts_a_long_word_to_the_room():
    text = "  - a " + "x" * 35 + " b"
    assert render(text, width=20).splitlines() == [
        "  - a", *["    " + "x" * 15 + "-"] * 2, "    xxxxx b",
    ]


def test_error_after_a_list_names_its_line():
    with pytest.raises(TextError, match="line 3: unknown directive: .foo"):
        render("- a\nb\n.foo")
