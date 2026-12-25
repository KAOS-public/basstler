import pytest

from render import render
from test_boxes import boxed, edge
from test_directives import assert_text_error
from test_render import run


def columns(count, *contents):
    return f".columns {count}\n" + "\n.next\n".join(contents) + "\n.end"


def test_example():
    result = run(["render", "--width", "21"], columns(2, "left", "right side"))
    printed = b"left        right\n            side\n"
    assert (result.returncode, result.stdout) == (0, printed)


@pytest.mark.parametrize("count, width, column", [
    (2, 20, 8), (2, 21, 9), (3, 32, 8), (4, 41, 8), (4, 60, 12),
])
def test_column_width_is_rounded_down(count, width, column):
    text = columns(count, *[".rule"] * count)
    assert render(text, width) == "   ".join(["-" * column] * count) + "\n"


@pytest.mark.parametrize("count, needed", [(2, 19), (3, 30), (4, 41)])
def test_columns_need_eight_characters(count, needed):
    # The box leaves four characters less than the width.
    text = ".box\n" + columns(count, "") + "\n.end"
    assert render(text, needed + 4) == f"{edge(needed + 4)}\n" * 2
    assert_narrow(text, needed + 3, 2)


def assert_narrow(text, width, line):
    with pytest.raises(Exception, match=f"^line {line}: too narrow$"):
        render(text, width)


def test_far_too_narrow():
    assert_narrow(".box\n.box\n.box\n.columns 4\n.end", 20, 4)


def test_item_in_column_needs_eight_characters():
    assert_narrow(columns(2, "  - a"), 21, 2)


def test_shorter_columns_are_followed_by_space():
    text = columns(3, "a", "b\n\nc\n\nd", "e\n\nf")
    assert render(text, 30) == (
        "a          b          e\n\n"
        "           c          f\n\n"
        "           d\n"
    )


def test_columns_never_reached_stay_empty():
    assert render(columns(4, "a", "b"), 41) == "a          b\n"


def test_empty_first_columns_keep_their_room():
    assert render(columns(3, "", "", "c"), 30) == " " * 22 + "c\n"


@pytest.mark.parametrize("contents", [
    [""], ["", ""], ["\n \n", ".align right"], [".columns 2\n.end"],
])
def test_block_without_printed_content_prints_nothing(contents):
    text = "a\n" + columns(2, *contents) + "\nb"
    assert render(text, 41) == "a\n\nb\n"


def test_block_is_a_part_of_its_own():
    text = "a\n" + columns(2, "b", "c") + "\nd"
    assert render(text, 21) == "a\n\nb           c\n\nd\n"


def test_each_column_is_laid_out_by_itself():
    text = columns(2, "# T\n+ a", "+ b\n.box\nc\n.end")
    assert render(text, 31) == (
        "T                1. b\n"
        "=\n"
        "                 +------------+\n"
        "1. a             | c          |\n"
        "                 +------------+\n"
    )


def test_settings_carry_on_and_end_with_the_block():
    text = columns(2, ".align right\n.set a x\na", "{a}") + "\nz"
    assert render(text, 21) == " " * 8 + "a" + " " * 11 + "x\n\nz\n"
    assert_text_error(text + "\n{a}", "line 9: unknown value: a")


def test_verbatim_keeps_blank_lines_and_next():
    text = columns(2, ".verbatim\n\n.next\n.end", "b")
    assert render(text, 21) == "            b\n.next\n"


def test_block_of_one_blank_verbatim_line_is_printed():
    assert render(columns(2, ".verbatim\n\n.end"), 21) == "\n"


def test_wide_verbatim_line_is_kept_whole():
    text = columns(2, ".verbatim\n" + "x" * 12 + "\ny\n.end", "a\n\nb")
    assert render(text, 21) == (
        "x" * 12 + "   a\ny\n" + " " * 12 + "b\n"
    )


def test_columns_in_box():
    text = ".box\n" + columns(2, "a", "b") + "\n.end"
    assert render(text, 25) == boxed(["a" + " " * 11 + "b"], 25)


def test_columns_in_columns():
    text = columns(2, columns(2, "a", "b"), "c")
    assert render(text, 41) == "a" + " " * 10 + "b" + " " * 10 + "c\n"


def test_number_of_columns_can_be_a_value():
    assert render(".set n 2\n" + columns("{n}", "a", "b"), 21) != ""


@pytest.mark.parametrize("text, message", [
    (".columns\n.end", "line 1: bad argument: .columns"),
    (".columns 1", "line 1: bad argument: .columns"),
    (".columns 5", "line 1: bad argument: .columns"),
    (".columns 02", "line 1: bad argument: .columns"),
    (".columns 2 3", "line 1: bad argument: .columns"),
    (".columns 2\n.next x", "line 2: bad argument: .next"),
    (".next", "line 1: no columns here"),
    (".columns 2\n.end\n.next", "line 3: no columns here"),
    (".columns 2\n.box\n.next", "line 3: no columns here"),
    (".columns 2\n.next\n.next", "line 3: too many columns"),
    (".columns 3\n.next\n.next\n.next", "line 4: too many columns"),
    ("a\n.columns 2\n.next", "line 2: not closed: .columns"),
])
def test_errors(text, message):
    assert_text_error(text, message)
