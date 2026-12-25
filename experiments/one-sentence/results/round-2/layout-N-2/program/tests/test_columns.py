import pytest

from test_boxes import box, narrow
from test_render import rendered, run


def columns(count, *contents):
    """Return the text of a block of `count` columns with these contents."""
    return f".columns {count}\n" + "\n.next\n".join(contents) + "\n.end"


def output(*lines):
    return "".join(line + "\n" for line in lines)


def assert_error(result, error):
    assert (result.returncode, result.stdout) == (1, error + "\n")


def test_example():
    result = run(columns(2, "left", "right side"), "render", "--width", "21")
    assert result.stdout == output("left        right", "            side")


@pytest.mark.parametrize("count, width", [(2, 28), (3, 18), (4, 12)])
def test_width_of_each_column(count, width):
    # At 60, the default: (60 - 3 * (count - 1)) // count, rounded down.
    text = columns(count, *[".rule"] * count)
    assert rendered(text) == output("   ".join(["-" * width] * count))


def test_shorter_columns_are_followed_by_space():
    text = columns(3, "a", "", "c\n\nd")
    # Each column is 18 wide at the default width.
    assert rendered(text) == output(
        "a" + " " * 41 + "c", "", " " * 42 + "d"
    )


def test_columns_never_reached_stay_empty():
    assert rendered(columns(4, "a")) == "a\n"


@pytest.mark.parametrize("contents", [[""], ["", ""], [".align right", ""]])
def test_block_that_prints_nothing(contents):
    assert rendered("a\n" + columns(2, *contents) + "\nb") == "a\n\nb\n"


def test_empty_verbatim_line_is_printed():
    assert rendered(columns(2, ".verbatim\n\n.end")) == "\n"


def test_block_is_its_own_part():
    text = "a\n" + columns(2, "b") + "\nc"
    assert rendered(text) == "a\n\nb\n\nc\n"


def test_columns_hold_anything():
    left = ".box\nx\n.end"
    right = "+ a\n+ b"
    drawn = box("x", width=28).splitlines()
    assert rendered(columns(2, left, right)) == output(
        f"{drawn[0]}   1. a", f"{drawn[1]}   2. b", drawn[2]
    )


def test_verbatim_keeps_next_and_is_shortened():
    text = columns(2, ".verbatim\n.next\n123456789\n.end", "b")
    assert narrow(text).stdout == output(".next      b", "12345...")


def test_columns_in_columns_and_in_a_box():
    text = ".box\n" + columns(2, "a", "b") + "\n.end"
    result = run(text, "render", "--width", "23")
    assert result.stdout == box("a" + " " * 10 + "b", width=23)
    nested = columns(2, columns(2, "a", "b"), "c")
    assert rendered(nested) == output(
        "a" + " " * 14 + "b" + " " * 15 + "c"
    )


def test_settings_carry_on_and_are_undone():
    text = columns(2, ".align right\n.set x y\na", "{x}")
    assert narrow(text).stdout == output("       a" + " " * 10 + "y")
    result = narrow(text + "\n{x}")
    assert result.stdout == "line 8: unknown value: x\n"


def test_list_ends_at_next():
    assert rendered(columns(2, "+ a", "+ b")) == output(
        "1. a" + " " * 27 + "1. b"
    )


@pytest.mark.parametrize("text, error", [
    (".columns", "line 1: bad argument: .columns"),
    (".columns 1", "line 1: bad argument: .columns"),
    (".columns 5", "line 1: bad argument: .columns"),
    (".columns 02", "line 1: bad argument: .columns"),
    (".columns 2 3", "line 1: bad argument: .columns"),
    (".next x", "line 1: bad argument: .next"),
    (".next", "line 1: no columns here"),
    (".box\n.next", "line 2: no columns here"),
    (".columns 2\n.box\n.next", "line 2: too narrow"),
    (".columns 2\n.end\n.next", "line 3: no columns here"),
    (".columns 2\n.next\n.next\n.foo", "line 3: too many columns"),
    (".columns 4", "line 1: too narrow"),
    ("a\n.columns 2\n.next", "line 2: not closed: .columns"),
    (".columns 3", "line 1: too narrow"),
    (".columns 2\n.columns 2", "line 2: too narrow"),
    (".columns 2\n.next\n  - a\n    - b\n.foo", "line 3: too narrow"),
])
def test_error(text, error):
    assert_error(narrow(text), error)


@pytest.mark.parametrize("text, error", [
    (".columns 2\n.box\n.next", "line 3: no columns here"),
    (".columns 4\n" + ".next\n" * 4, "line 5: too many columns"),
])
def test_error_in_wide_columns(text, error):
    assert_error(run(text, "render"), error)


def test_least_width_of_a_column():
    # Two columns of 8 need 19 characters; the narrowest width is 20.
    assert narrow(columns(2, "a")).returncode == 0
    assert run(columns(3, "a"), "render", "--width", "30").returncode == 0
    assert run(columns(3, "a"), "render", "--width", "29").returncode == 1
