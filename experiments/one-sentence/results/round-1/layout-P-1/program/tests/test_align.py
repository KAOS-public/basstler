import pytest

from align import ALIGNERS, align_center, align_justify, align_left, align_right


def test_there_are_four_alignments():
    assert sorted(ALIGNERS) == ["center", "justify", "left", "right"]


@pytest.mark.parametrize("aligner", ALIGNERS.values())
def test_no_lines_stay_no_lines(aligner):
    assert aligner([], 20) == []


@pytest.mark.parametrize("aligner", ALIGNERS.values())
def test_full_line_stays_as_it_is(aligner):
    lines = ["a" * 9 + " " + "b" * 10, "c" * 20]
    assert aligner(lines, 20) == lines


def test_left_keeps_the_lines():
    assert align_left(["a b", "c"], 20) == ["a b", "c"]


def test_right_ends_every_line_at_the_edge():
    assert align_right(["a b", "c"], 20) == [" " * 17 + "a b", " " * 19 + "c"]


@pytest.mark.parametrize("length, indentation", [
    (1, 9), (2, 9), (17, 1), (18, 1), (19, 0),
])
def test_center_has_the_smaller_half_on_the_left(length, indentation):
    line = "a" * length
    assert align_center([line], 20) == [" " * indentation + line]


@pytest.mark.parametrize("width", [20, 21])
def test_center_rounds_down_for_every_width(width):
    assert align_center(["ab"], width) == [" " * 9 + "ab"]


@pytest.mark.parametrize("line, stretched", [
    ("aa bb cc dd ee", "aa   bb   cc  dd  ee"),
    ("a b", "a" + " " * 18 + "b"),
    ("a b c", "a" + " " * 9 + "b" + " " * 8 + "c"),
    ("aaaa bbbb cccc dddd", "aaaa  bbbb cccc dddd"),
    ("abc", "abc"),
])
def test_justify_hands_out_spaces_from_the_left(line, stretched):
    assert align_justify([line, "z z"], 20) == [stretched, "z z"]


def test_justify_leaves_only_the_last_line():
    assert align_justify(["a b", "a b", "a b"], 20) == [
        "a" + " " * 18 + "b", "a" + " " * 18 + "b", "a b",
    ]
