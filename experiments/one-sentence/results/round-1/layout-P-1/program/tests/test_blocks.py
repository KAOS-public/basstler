import pytest

from blocks import split_blocks
from bullets import BulletList, Item
from directives import Box, Rule
from errors import TextError
from headings import Heading


def test_heading_ends_a_paragraph_and_the_next_line_starts_anew():
    assert split_blocks("one\n# Two\nthree\nfour", 60) == [
        ["one"],
        Heading(1, "Two"),
        ["three", "four"],
    ]


def test_neighbouring_headings_stay_apart():
    assert split_blocks("\n## One\n### Two\n\n", 60) == [
        Heading(2, "One"),
        Heading(3, "Two"),
    ]


def test_other_lines_with_hashes_belong_to_the_paragraph():
    assert split_blocks("one\n#two\n #  three\n#", 60) == [
        ["one", "#two", "#", "three", "#"],
    ]


def test_directive_ends_a_paragraph_and_the_next_line_starts_anew():
    assert split_blocks("one\n.rule\ntwo\n.rule\n.rule\n# Three", 60) == [
        ["one"], Rule(), ["two"], Rule(), Rule(), Heading(1, "Three"),
    ]


@pytest.mark.parametrize("text, message", [
    ("a\n\n.foo\n.rule x", "line 3: unknown directive: .foo"),
    ("# A\n.rule x\n.foo", "line 2: bad argument: .rule"),
])
def test_first_wrong_line_is_reported(text, message):
    with pytest.raises(TextError) as raised:
        split_blocks(text, 60)
    assert str(raised.value) == message


@pytest.mark.parametrize("line, block", [
    ("# Two", Heading(1, "Two")),
    (".rule", Rule()),
])
def test_heading_or_directive_ends_a_list(line, block):
    assert split_blocks(f"- one\n{line}\ntwo\n{line}\n- three", 60) == [
        BulletList([Item(1, ["one"])]),
        block,
        ["two"],
        block,
        BulletList([Item(1, ["three"])]),
    ]


def error_of(text, width):
    with pytest.raises(TextError) as raised:
        split_blocks(text, width)
    return str(raised.value)


def test_box_holds_the_blocks_up_to_its_end():
    text = "a\n.box  Two \t words \nb\n.box\n.end\n- c\n.end\nd"
    assert split_blocks(text, 60) == [
        ["a"],
        Box("Two words", [["b"], Box(""), BulletList([Item(1, ["c"])])]),
        ["d"],
    ]


@pytest.mark.parametrize("text, message", [
    (".end", "line 1: nothing to end"),
    (".box\n.end\na\n\n.end\n.foo", "line 5: nothing to end"),
    ("a\n.box T\nb", "line 2: not closed: .box"),
    (".box\n.box\n", "line 2: not closed: .box"),
    (".box\n.box\n.end\n", "line 1: not closed: .box"),
    (".box\n.foo", "line 2: unknown directive: .foo"),
    (".box\n.end now", "line 2: bad argument: .end"),
    (".end now", "line 1: bad argument: .end"),
])
def test_wrong_block_structure_is_reported(text, message):
    assert error_of(text, 60) == message


@pytest.mark.parametrize("boxes, width", [(1, 12), (2, 20), (3, 20)])
def test_box_may_leave_eight_characters(boxes, width):
    split_blocks(".box\n" * boxes + ".end\n" * boxes, width)


@pytest.mark.parametrize("text, width, line_number", [
    (".box", 11, 1),
    (".box\n" * 4 + ".foo", 20, 4),
    (".box\n.box\n- a\n  - b\n    - c\n.foo", 20, 5),
    (".box\n.box\ntext\n    - c", 20, 4),
])
def test_too_little_room_is_reported_at_its_first_line(text, width,
                                                       line_number):
    assert error_of(text, width) == f"line {line_number}: too narrow"


@pytest.mark.parametrize("marker, width", [
    ("-", 14), ("  -", 16), ("    -", 18),
    ("+", 15), ("  +", 17), ("    +", 19),
])
def test_item_needs_eight_characters(marker, width):
    text = f".box\n{marker} a\n.end"
    split_blocks(text, width)
    assert error_of(text, width - 1) == "line 2: too narrow"


def test_item_is_measured_in_the_room_after_a_box_has_ended():
    split_blocks(".box\n.box\n.end\n.end\n    - a", 20)


def test_tenth_item_has_less_room():
    text = ".box\n" + "+ a\n" * 10 + ".foo"
    assert error_of(text, 15) == "line 11: too narrow"
    assert error_of(text, 16) == "line 12: unknown directive: .foo"


@pytest.mark.parametrize("between", [
    "", " \t", "# Title", ".rule", ".align left", ".end\n.box",
])
def test_numbers_start_anew_in_every_list(between):
    text = ".box\n" + "+ a\n" * 9 + f"{between}\n+ a\n.end"
    split_blocks(text, 15)


def test_lines_of_text_do_not_end_a_list():
    text = ".box\n" + "+ a\nmore\n" * 10 + ".end"
    assert error_of(text, 15) == "line 20: too narrow"
