import pytest

from directives import TextError
from layout import render


def test_example():
    assert render("- one\ngoes on\n  - two") == ["- one goes on", "  - two"]


@pytest.mark.parametrize("indent", ["", "  ", "    "])
def test_levels(indent):
    assert render(f"{indent}-\t a \t b ") == [f"{indent}- a b"]


@pytest.mark.parametrize("line", [
    " - x", "   - x", "     - x", "      - x", "\t- x", "  \t- x",
    "-", "-  \t", "-x", "* x", "a - x",
])
def test_other_lines_are_text(line):
    words = line.split()
    assert render(f"a\n{line}\nb") == [" ".join(["a", *words, "b"])]
    assert render(f"- a\n{line}\nb") == [" ".join(["-", "a", *words, "b"])]


def test_levels_follow_in_any_order():
    assert render("    - a\n- b\n    - c\n  - d") == [
        "    - a", "- b", "    - c", "  - d"]


def test_item_ends_a_paragraph_and_the_list_is_its_own_part():
    assert render("a\nb\n- c\n- d") == ["a b", "", "- c", "- d"]


@pytest.mark.parametrize("separator, between", [
    ("", [""]),
    ("# T", ["", "T", "=", ""]),
    (".rule", ["", "-" * 20, ""]),
])
def test_what_ends_a_list(separator, between):
    assert render(f"- a\n{separator}\n- b", 20) == ["- a", *between, "- b"]


def test_text_after_a_blank_line_is_a_paragraph():
    assert render("- a\n\nb") == ["- a", "", "b"]


@pytest.mark.parametrize("indent", ["", "  ", "    "])
def test_item_is_filled_into_the_room_left(indent):
    room = 20 - len(indent) - 2
    first, second = "a" * (room - 2), "b"
    assert render(f"{indent}- {first} {second}", 20) == [
        f"{indent}- {first} b"]
    assert render(f"{indent}- {first} bb", 20) == [
        f"{indent}- {first}", f"{indent}  bb"]


def test_long_word_in_an_item_is_cut_to_the_room():
    assert render("  - " + "x" * 35, 20) == [
        "  - " + "x" * 15 + "-", "    " + "x" * 15 + "-", "    xxxxx"]


def test_numbered_example():
    text = "+ wash\n  + hands\n  - face\n  + feet\n+ eat\n  + bread"
    assert render(text) == [
        "1. wash", "  1. hands", "  - face", "  2. feet",
        "2. eat", "  1. bread"]


@pytest.mark.parametrize("indent", ["", "  ", "    "])
def test_numbered_levels(indent):
    assert render(f"{indent}+\t a \t b ") == [f"{indent}1. a b"]


@pytest.mark.parametrize("line", [
    " + x", "      + x", "\t+ x", "+", "+  \t", "+x", "a + x",
])
def test_other_lines_with_a_plus_are_text(line):
    words = line.split()
    assert render(f"a\n{line}\nb") == [" ".join(["a", *words, "b"])]
    assert render(f"+ a\n{line}\nb") == [" ".join(["1.", "a", *words, "b"])]


@pytest.mark.parametrize("between", ["- x", "  - x", "    + x"])
def test_numbering_goes_on_past_the_same_and_lower_levels(between):
    assert render(f"+ a\n{between}\n+ b")[-1] == "2. b"


@pytest.mark.parametrize("higher", ["- x", "+ x", "  - x", "  + x"])
def test_item_of_a_higher_level_restarts_the_numbering(higher):
    assert render(f"    + a\n{higher}\n    + b")[-1] == "    1. b"


def test_numbering_without_a_parent_item():
    assert render("    + a\n  + b\n    + c\n+ d\n  + e") == [
        "    1. a", "  1. b", "    1. c", "1. d", "  1. e"]


@pytest.mark.parametrize("separator", [
    "", "# T", ".rule", ".align right", ".box\n.end",
])
def test_each_list_is_numbered_from_one(separator):
    assert render(f"+ a\n{separator}\n+ b")[-1].strip() == "1. b"


def test_list_in_a_box_is_numbered_on_its_own():
    edge = "+" + "-" * 18 + "+"
    assert render("+ a\n.box\n+ b\n.end\n+ c", 20) == [
        "1. a", "", edge, "| 1. b             |", edge, "", "1. c"]


def test_numbered_list_after_a_paragraph():
    assert render("a\n+ b") == ["a", "", "1. b"]


def test_further_lines_follow_the_digits_of_the_number():
    text = "\n".join(["+ x"] * 8 + ["+ " + "a" * 17 + " b"] * 2)
    assert render(text, 20)[8:] == [
        "9. " + "a" * 17, "   b",
        "10. " + "a" * 15 + "-", "    aa b"]


def test_longer_number_can_make_the_room_too_narrow():
    # "    9. " leaves 8 of 15 characters, "    10. " only 7.
    text = "    + x\n" * 9
    assert render(".box\n" + text + ".end", 19)
    with pytest.raises(TextError) as error:
        render(".box\n" + text + "    + x\n.end", 19)
    assert str(error.value) == "line 11: too narrow"
