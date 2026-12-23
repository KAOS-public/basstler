import pytest

from bullets import BulletList, Item, Numbering, list_lines, read_item


@pytest.mark.parametrize("line, item", [
    ("- one", Item(1, ["one"])),
    ("  - one two", Item(2, ["one", "two"])),
    ("    -\t one \t two  ", Item(3, ["one", "two"])),
    ("- -", Item(1, ["-"])),
    ("- # one", Item(1, ["#", "one"])),
    ("- .rule", Item(1, [".rule"])),
])
def test_item_lines_are_read(line, item):
    assert read_item(line) == item


@pytest.mark.parametrize("line", [
    "", "    ", "one", "-", "- ", "  -  \t", "-one", "-- one", "* one",
    " - one", "   - one", "     - one", "      - one", "\t- one",
    "  \t- one", "one - two",
])
def test_other_lines_are_ordinary_text(line):
    assert read_item(line) is None


def test_items_are_indented_by_their_level_without_empty_lines():
    items = [Item(3, ["c"]), Item(1, ["a"]), Item(2, ["b"])]
    assert list_lines(BulletList(items), 20) == ["    - c", "- a", "  - b"]


@pytest.mark.parametrize("level, start", [(1, "- "), (2, "  - "),
                                          (3, "    - ")])
def test_item_is_filled_into_the_room_that_is_left(level, start):
    room = 20 - len(start)
    words = ["a" * (room - 2), "b", "c"]
    assert list_lines(BulletList([Item(level, words)]), 20) == [
        start + "a" * (room - 2) + " b",
        " " * len(start) + "c",
    ]


def test_long_word_is_cut_into_the_room_under_the_first_word():
    item = Item(2, ["x" * 35, "y"])
    assert list_lines(BulletList([item]), 20) == [
        "  - " + "x" * 15 + "-",
        "    " + "x" * 15 + "-",
        "    xxxxx y",
    ]


@pytest.mark.parametrize("line, item", [
    ("+ one", Item(1, ["one"], "+")),
    ("  + one two", Item(2, ["one", "two"], "+")),
    ("    +\t one", Item(3, ["one"], "+")),
    ("+ -", Item(1, ["-"], "+")),
])
def test_numbered_item_lines_are_read(line, item):
    assert read_item(line) == item


@pytest.mark.parametrize("line", [
    "+", "+ ", "+one", "++ one", "+- one", "-+ one", " + one", "      + one",
    "\t+ one", "+--- title ---+",
])
def test_other_lines_with_plus_are_ordinary_text(line):
    assert read_item(line) is None


def markers_of(*lines):
    numbering = Numbering()
    return [numbering.number(read_item(line)).marker for line in lines]


@pytest.mark.parametrize("lines, markers", [
    (["+ a", "+ b", "+ c"], ["1.", "2.", "3."]),
    (["+ a", "- b", "+ c"], ["1.", "-", "2."]),
    (["+ a", "  + b", "    + c", "  + d", "+ e"],
     ["1.", "1.", "1.", "2.", "2."]),
    (["  + a", "+ b", "  + c"], ["1.", "1.", "1."]),
    (["  + a", "- b", "  + c"], ["1.", "-", "1."]),
    (["    + a", "  - b", "    + c"], ["1.", "-", "1."]),
    (["  + a", "    - b", "  + c"], ["1.", "-", "2."]),
    (["    + a", "+ b", "    + c"], ["1.", "1.", "1."]),
])
def test_items_are_numbered_by_level(lines, markers):
    assert markers_of(*lines) == markers


def test_longer_number_moves_the_text_and_the_further_lines():
    items = [Item(2, ["a" * 14, "b"], "9."), Item(2, ["a" * 14], "10.")]
    assert list_lines(BulletList(items), 20) == [
        "  9. " + "a" * 14,
        "     b",
        "  10. " + "a" * 14,
    ]
