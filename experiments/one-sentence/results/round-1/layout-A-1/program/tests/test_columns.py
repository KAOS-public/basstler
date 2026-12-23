import pytest

from test_boxes import assert_error, narrow
from test_render import render


def columns(count, *lines):
    return "\n".join([f".columns {count}", *lines, ".end"])


def test_example():
    text = columns(2, "left", ".next", "right side")
    printed = render(text, "--width", "21")
    assert printed == "left        right\n            side\n"


@pytest.mark.parametrize(
    "count, width, column",
    [(2, 20, 8), (2, 21, 9), (3, 30, 8), (3, 32, 8), (4, 41, 8), (4, 45, 9)],
)
def test_columns_have_the_same_width_rounded_down(count, width, column):
    lines = [".rule", *[".next", ".rule"] * (count - 1)]
    printed = render(columns(count, *lines), "--width", str(width))
    assert printed == "   ".join(["-" * column] * count) + "\n"


def test_shorter_columns_are_followed_by_empty_space():
    text = columns(3, "a", ".next", "b", "", "c", ".next", "d")
    printed = render(text, "--width", "30")
    gap = " " * 10
    assert printed == f"a{gap}b{gap}d\n\n{' ' * 11}c\n"


def test_empty_column_between_others():
    text = columns(3, ".next", ".next", "c")
    assert render(text, "--width", "30") == " " * 22 + "c\n"


@pytest.mark.parametrize("lines", [(), (".next",), (".verbatim", ".end")])
def test_block_that_prints_nothing(lines):
    assert render(f"a\n{columns(2, *lines)}\nb") == "a\n\nb\n"


def test_block_is_one_part_set_apart():
    text = f"a\n{columns(2, 'x')}\nb"
    assert narrow(text) == ["a", "", "x", "", "b"]


def test_settings_carry_on_and_end_with_the_block():
    text = columns(2, ".align right", "a", ".next", "b") + "\nc"
    assert narrow(text) == [f"{'a':>8}   {'b':>8}", "", "c"]


def test_alignment_is_inherited():
    text = ".align right\n" + columns(2, "a")
    assert narrow(text) == [f"{'a':>8}"]


def test_values_carry_on():
    text = columns(2, ".set x hi", ".next", "{x}") + "\n{x}"
    assert narrow(text) == [" " * 11 + "hi", "", "hi"]


def test_next_ends_paragraphs_and_numbering():
    text = columns(2, "+ a", ".next", "+ b")
    assert render(text, "--width", "25") == "1. a          1. b\n"


def test_columns_hold_boxes_and_columns():
    text = columns(2, ".box", "a", ".end", ".next", "b")
    assert render(text, "--width", "27") == (
        "+----------+   b\n| a        |\n+----------+\n"
    )
    inner = columns(2, "x", ".next", "y")
    text = columns(2, inner, ".next", "z")
    assert render(text, "--width", "41").split() == ["x", "y", "z"]


def test_columns_in_a_box():
    text = f".box\n{columns(2, 'a', '.next', 'b')}\n.end"
    printed = render(text, "--width", "23").splitlines()
    assert printed[1] == f"| {'a':<11}{'b':<8} |"


def test_next_in_verbatim_is_text():
    text = columns(2, ".verbatim", ".next", ".end")
    assert narrow(text) == [".next"]


def test_long_verbatim_line_is_kept_whole():
    text = columns(2, ".verbatim", "a" * 12, ".end", ".next", "b")
    assert narrow(text) == ["a" * 12 + "   b"]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (".columns", "line 1: bad argument: .columns"),
        (".columns 1", "line 1: bad argument: .columns"),
        (".columns 5", "line 1: bad argument: .columns"),
        (".columns 02", "line 1: bad argument: .columns"),
        (".columns 2 3", "line 1: bad argument: .columns"),
        (".columns 2\n.next x", "line 2: bad argument: .next"),
        (".next", "line 1: no columns here"),
        (".box\n.next", "line 2: no columns here"),
        (".box\n.columns 2\n.end\n.next", "line 4: no columns here"),
        (".columns 2\n.end\n.next", "line 3: no columns here"),
        (".columns 2\n.next\n.next", "line 3: too many columns"),
        (".columns 4" + "\n.next" * 4, "line 1: too narrow"),
        (".columns 2\na", "line 1: not closed: .columns"),
        (".columns 2\n.next", "line 1: not closed: .columns"),
    ],
)
def test_column_errors(text, message):
    assert_error(text, message, width=23 if text.startswith(".box") else 20)


def test_next_in_a_box_inside_a_column():
    text = ".columns 2\n.box\n.next"
    assert_error(text, "line 3: no columns here", width=27)


@pytest.mark.parametrize("count", [2, 3, 4])
def test_one_next_too_many(count):
    text = f".columns {count}" + "\n.next" * count
    assert_error(text, f"line {count + 1}: too many columns", width=60)


def test_width_one_short_of_eight_per_column():
    assert_error(".columns 3", "line 1: too narrow", width=29)
