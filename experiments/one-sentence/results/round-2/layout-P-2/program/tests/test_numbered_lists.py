import pytest

from render import render
from test_render import run


def test_example():
    text = "+ wash\n  + hands\n  - face\n  + feet\n+ eat\n  + bread\n"
    printed = (
        b"1. wash\n  1. hands\n  - face\n  2. feet\n2. eat\n  1. bread\n"
    )
    result = run(["render"], text)
    assert (result.returncode, result.stdout) == (0, printed)


@pytest.mark.parametrize("line", [
    " + a", "   + a", "      + a", "\t+ a", "+a", "+", "+ ", "++ a", "a + b",
])
def test_other_lines_with_plus_are_text(line):
    assert render(f"x\n{line}") == " ".join(["x", *line.split()]) + "\n"


def test_blanks_after_plus_and_further_signs():
    assert render("+\t  + a\n+  -") == "1. + a\n2. -\n"


def test_item_of_either_kind_on_higher_level_restarts_deeper_levels():
    text = "    + a\n  - b\n    + c\n  + d\n    + e\n+ f\n  + g\n    + h"
    printed = (
        "    1. a\n  - b\n    1. c\n  1. d\n    1. e\n"
        "1. f\n  1. g\n    1. h\n"
    )
    assert render(text) == printed


def test_deeper_and_same_level_items_do_not_restart():
    text = "  + a\n    - b\n  - c\n    + d\n  + e"
    printed = "  1. a\n    - b\n  - c\n    1. d\n  2. e\n"
    assert render(text) == printed


def test_skipped_level_keeps_counting():
    text = "+ a\n    + b\n    + c\n+ d\n    + e"
    printed = "1. a\n    1. b\n    2. c\n2. d\n    1. e\n"
    assert render(text) == printed


@pytest.mark.parametrize("between", [
    "", " \t", "# T", ".rule", ".align left", ".box\n.end",
])
def test_each_list_starts_at_one(between):
    printed = render(f"+ a\n{between}\n+ b")
    assert printed.startswith("1. a\n")
    assert printed.endswith("\n1. b\n")


def test_list_in_box_is_numbered_on_its_own():
    printed = render("+ a\n.box\n+ b\n.end\n+ c", 20)
    assert "| 1. b " in printed
    assert printed.endswith("\n1. c\n")


def test_further_lines_start_under_first_word_as_number_grows():
    text = "+ x\n" * 8 + "  + " + "a" * 30 + "\n+ " + "b" * 30
    text += "\n+ cccccccccc dddddd\ne"
    lines = render(text, 20).splitlines()
    assert lines[8:] == [
        "  1. " + "a" * 14 + "-", "     " + "a" * 14 + "-", "     aa",
        "9. " + "b" * 16 + "-", "   " + "b" * 14,
        "10. cccccccccc", "    dddddd e",
    ]


@pytest.mark.parametrize("indent", ["", "  ", "    "])
def test_item_needs_eight_characters(indent):
    width = len(indent) + 3 + 8 + 4
    assert render(f".box\n{indent}+ a\n.end", width)
    with pytest.raises(Exception, match="^line 2: too narrow$"):
        render(f".box\n{indent}+ a\n.end", width - 1)


def test_longer_number_can_make_item_too_narrow():
    # The box leaves 11 characters: enough for "9. " but not for "10. ".
    items = "+ a\n" * 9
    assert render(f".box\n{items}.end", 15)
    with pytest.raises(Exception, match="^line 11: too narrow$"):
        render(f".box\n{items}+ a\n.foo", 15)
