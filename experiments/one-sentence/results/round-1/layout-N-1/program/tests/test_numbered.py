import pytest

from errors import TextError
from render import render


def test_prints_the_example():
    text = "+ wash\n  + hands\n  - face\n  + feet\n+ eat\n  + bread"
    assert render(text) == (
        "1. wash\n  1. hands\n  - face\n  2. feet\n2. eat\n  1. bread\n")


@pytest.mark.parametrize("line, printed", [
    ("+ x", "1. x"),
    ("  + x", "  1. x"),
    ("    + x", "    1. x"),
    ("+\t \tx \t y ", "1. x y"),
    ("+ + x", "1. + x"),
])
def test_prints_a_numbered_item(line, printed):
    assert render(line) == printed + "\n"


@pytest.mark.parametrize("line", [
    "+", "+ ", "+x", " + x", "   + x", "      + x", "\t+ x", "+-- x --+",
])
def test_other_lines_are_ordinary_text(line):
    words = " ".join(line.split())
    assert render(f"+ a\n{line}\nb") == f"1. a {words} b\n"


@pytest.mark.parametrize("text, printed", [
    # Bullets of the same level and items of lower levels do not reset.
    ("+ a\n- b\n    + c\n+ d", "1. a\n- b\n    1. c\n2. d\n"),
    # A higher level of either kind does.
    ("  + a\n- b\n  + c", "  1. a\n- b\n  1. c\n"),
    ("    + a\n  - b\n    + c", "    1. a\n  - b\n    1. c\n"),
    ("    + a\n+ b\n    + c", "    1. a\n1. b\n    1. c\n"),
    # A level that was skipped keeps counting.
    ("+ a\n    + b\n    + c\n+ d", "1. a\n    1. b\n    2. c\n2. d\n"),
])
def test_numbers_each_level(text, printed):
    assert render(text) == printed


@pytest.mark.parametrize("end", [
    "", "# H", ".rule", ".align left", ".box\n.end",
])
def test_a_new_list_starts_at_one(end):
    lines = render(f"+ a\n{end}\n+ b").splitlines()
    assert lines[0] == "1. a"
    assert lines[-1] == "1. b"


def test_numbers_inside_a_box_start_anew():
    assert render("+ a\n.box\n+ b\n.end", width=20).splitlines() == [
        "1. a", "", "+" + "-" * 18 + "+",
        "| 1. b" + " " * 13 + "|", "+" + "-" * 18 + "+",
    ]


def test_further_lines_start_under_the_first_word_of_their_item():
    text = "+ x\n" * 9 + "+ " + "a" * 16 + " b"
    assert render(text, width=20).splitlines()[8:] == [
        "9. x", "10. " + "a" * 16, "    b"]
    assert render("+ " + "a" * 17 + " b", width=20) == (
        "1. " + "a" * 17 + "\n   b\n")


def test_more_digits_can_make_an_item_too_narrow():
    # In a box in a box the width is 21 - 8 = 13. "  9. " leaves 8 of it,
    # "  10. " only 7. The tenth item stands in line 12.
    def boxed(count):
        return ".box\n.box\n" + "  + x\n" * count + ".end\n.end"

    assert render(boxed(9), width=21)
    with pytest.raises(TextError, match="line 12: too narrow"):
        render(boxed(10), width=21)
