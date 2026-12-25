import pytest

from test_render import rendered, run


def narrow(text):
    return run(text, "render", "--width", "20")


def test_example():
    text = "+ wash\n  + hands\n  - face\n  + feet\n+ eat\n  + bread\n"
    assert rendered(text) == (
        "1. wash\n  1. hands\n  - face\n  2. feet\n2. eat\n  1. bread\n"
    )


@pytest.mark.parametrize("line, printed", [
    ("+ a", "1. a"),
    ("  + a", "  1. a"),
    ("    + a", "    1. a"),
    ("+\ta \t b  ", "1. a b"),
    ("+ + a", "1. + a"),
])
def test_numbered_item(line, printed):
    assert rendered(line) == printed + "\n"


@pytest.mark.parametrize("line", [
    "+", "+ ", "+a", " + a", "   + a", "      + a", "\t+ a", "a + b",
])
def test_other_lines_are_text(line):
    text = " ".join(line.split())
    assert rendered(f"x\n{line}\ny") == f"x {text} y\n"


@pytest.mark.parametrize("text, printed", [
    # Bullets of the same level do not restart the numbers.
    ("+ a\n- b\n+ c", "1. a\n- b\n2. c\n"),
    # Items of a lower level do not either.
    ("+ a\n    - b\n  + c\n+ d", "1. a\n    - b\n  1. c\n2. d\n"),
    # A higher level of either kind does.
    ("  + a\n- b\n  + c", "  1. a\n- b\n  1. c\n"),
    ("    + a\n  - b\n    + c", "    1. a\n  - b\n    1. c\n"),
    ("    + a\n+ b\n    + c", "    1. a\n1. b\n    1. c\n"),
    # A higher level leaves the levels above it alone.
    ("+ a\n  + b\n    + c\n  + d\n    + e\n+ f",
     "1. a\n  1. b\n    1. c\n  2. d\n    1. e\n2. f\n"),
])
def test_numbers(text, printed):
    assert rendered(text) == printed


@pytest.mark.parametrize("between", ["", "# h", ".rule", ".box\n.end"])
def test_new_list_starts_at_one(between):
    output = rendered(f"+ a\n{between}\n+ b")
    assert output.startswith("1. a\n")
    assert output.endswith("\n1. b\n")


def test_lists_around_and_inside_a_box_are_numbered_apart():
    output = rendered("+ a\n.box\n+ b\n.end\n+ c")
    assert [line.strip("| ") for line in output.splitlines()
            if "." in line] == ["1. a", "1. b", "1. c"]


def test_further_lines_start_under_the_first_word_of_their_item():
    words = "b" * 10
    result = narrow("+ a\n" * 9 + f"+ {words}\n{words}")
    lines = result.stdout.splitlines()
    assert lines[8:] == ["9. a", f"10. {words}", f"    {words}"]


def test_long_word_is_cut_to_the_room_beside_the_number():
    result = narrow("+ a\n" * 9 + "+ " + "x" * 20)
    assert result.stdout.splitlines()[9:] == ["10. " + "x" * 15 + "-", "    xxxxx"]


@pytest.mark.parametrize("count, returncode, last", [
    (99, 0, "| | 99. a        | |"),
    (100, 1, "line 102: too narrow"),
])
def test_one_more_digit_can_make_an_item_too_narrow(count, returncode, last):
    # Two boxes leave 12: `99. ` leaves 8 for the text, `100. ` only 7.
    result = narrow(".box\n.box\n" + "+ a\n" * count + ".end\n.end")
    assert result.returncode == returncode
    # Without an error, the two lower edges follow the last item.
    lines = result.stdout.splitlines()
    assert lines[-1 if returncode else -3] == last
