import pytest

from test_render import render

RULE = "-" * 60


def test_example():
    assert render("- one\ngoes on\n  - two") == "- one goes on\n  - two\n"


@pytest.mark.parametrize(
    "line, printed",
    [
        ("- a", "- a"),
        ("  - a", "  - a"),
        ("    - a", "    - a"),
        ("-\t  a \t b  ", "- a b"),
        ("- - a", "- - a"),
        ("- # a", "- # a"),
        ("- .rule", "- .rule"),
    ],
)
def test_item(line, printed):
    assert render(line) == f"{printed}\n"


@pytest.mark.parametrize(
    "line",
    [" - a", "   - a", "     - a", "      - a", "\t- a", "  \t- a", "-a",
     "-", "- \t ", "-- a", "* a"],
)
def test_lines_that_are_no_item(line):
    words = " ".join(line.split())
    assert render(f"x\n{line}\ny") == f"x {words} y\n"
    assert render(f"- x\n{line}") == f"- x {words}\n"


def test_levels_may_follow_in_any_order():
    text = "    - a\n- b\n    - c\n  - d"
    assert render(text) == "    - a\n- b\n    - c\n  - d\n"


def test_indented_text_belongs_to_the_item():
    assert render("- a\n      b\n\tc") == "- a b c\n"


def test_item_ends_paragraph():
    assert render("one\n- two") == "one\n\n- two\n"


@pytest.mark.parametrize(
    "between, printed",
    [
        ("", ""),
        (" \t ", ""),
        ("# h", "h\n=\n\n"),
        (".rule", f"{RULE}\n\n"),
    ],
)
def test_what_ends_a_list(between, printed):
    assert render(f"- a\n{between}\n- b") == f"- a\n\n{printed}- b\n"


def test_text_after_a_blank_line_is_a_paragraph():
    assert render("- a\n\nb\nc") == "- a\n\nb c\n"


@pytest.mark.parametrize("level", [1, 2, 3])
def test_item_is_filled_into_the_room_that_is_left(level):
    indent = "  " * (level - 1)
    room = 20 - len(indent) - 2
    first, second = "a" * 4, "b" * (room - 5)
    start = f"{indent}- {first}"
    fitting = render(f"{indent}- {first} {second}", "--width", "20")
    assert fitting == f"{start} {second}\n"
    wrapped = render(f"{indent}- {first} {second}b", "--width", "20")
    assert wrapped == f"{start}\n{indent}  {second}b\n"


def test_long_word_in_an_item_is_cut():
    printed = render("  - " + "a" * 35, "--width", "20")
    assert printed.splitlines() == [
        "  - " + "a" * 15 + "-", "    " + "a" * 15 + "-", "    aaaaa"
    ]
