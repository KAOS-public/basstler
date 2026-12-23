import pytest

from test_render import render, run


def test_example():
    text = "+ wash\n  + hands\n  - face\n  + feet\n+ eat\n  + bread"
    assert render(text) == (
        "1. wash\n  1. hands\n  - face\n  2. feet\n2. eat\n  1. bread\n"
    )


@pytest.mark.parametrize(
    "line, printed",
    [
        ("+ a", "1. a"),
        ("    + a", "    1. a"),
        ("+\t  a \t b  ", "1. a b"),
        ("+ + a", "1. + a"),
    ],
)
def test_numbered_item(line, printed):
    assert render(line) == f"{printed}\n"


@pytest.mark.parametrize(
    "line", [" + a", "      + a", "\t+ a", "+a", "+", "+ \t ", "++ a"]
)
def test_lines_that_are_no_numbered_item(line):
    words = " ".join(line.split())
    assert render(f"x\n{line}") == f"x {words}\n"


@pytest.mark.parametrize(
    "text, printed",
    [
        ("+ a\n- b\n+ c", "1. a\n- b\n2. c\n"),
        ("+ a\n  - b\n+ c", "1. a\n  - b\n2. c\n"),
        ("  + a\n- b\n  + c", "  1. a\n- b\n  1. c\n"),
        ("    + a\n  - b\n    + c", "    1. a\n  - b\n    1. c\n"),
        ("    + a\n+ b\n    + c", "    1. a\n1. b\n    1. c\n"),
        ("  + a\n    + b\n  + c", "  1. a\n    1. b\n  2. c\n"),
    ],
)
def test_numbers(text, printed):
    assert render(text) == printed


@pytest.mark.parametrize("between", ["", "# h", ".rule", ".align left"])
def test_a_new_list_starts_at_one(between):
    printed = render(f"+ a\n{between}\n+ b")
    assert printed.startswith("1. a\n")
    assert printed.endswith("\n1. b\n")


def test_a_box_has_lists_of_its_own():
    printed = render("+ a\n.box\n+ b\n.end\n+ c", "--width", "20")
    assert "1. a\n" in printed
    assert "| 1. b " in printed
    assert printed.endswith("\n1. c\n")


def test_continued_text_is_filled_under_the_first_word():
    text = "+ a\n" * 9 + "+ " + "b" * 10 + "\n" + "c" * 6
    printed = render(text, "--width", "20").splitlines()
    assert printed[-2:] == ["10. " + "b" * 10, "    " + "c" * 6]


@pytest.mark.parametrize("number, room", [(9, 17), (10, 16)])
def test_more_digits_leave_less_room(number, room):
    text = "+ a\n" * (number - 1) + "+ " + "b" * (room + 1)
    start = f"{number}. "
    printed = render(text, "--width", "20").splitlines()
    assert printed[-2:] == [
        start + "b" * (room - 1) + "-", " " * len(start) + "bb"
    ]


def test_number_may_leave_too_little_room():
    # Two boxes leave 12 characters: 8 after "99. " but only 7 after "100. ".
    boxes, ends = ".box\n.box\n", ".end\n.end\n"
    render(boxes + "+ a\n" * 99 + ends, "--width", "20")
    result = run(boxes + "+ a\n" * 100 + ends, "render", "--width", "20")
    assert result.returncode == 1
    assert result.stdout.decode().splitlines() == ["line 102: too narrow"]
