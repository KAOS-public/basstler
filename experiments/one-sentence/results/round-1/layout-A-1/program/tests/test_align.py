import sys
from pathlib import Path

import pytest

from test_render import render, run

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from align import stretch  # noqa: E402

# Two lines at width 20: "aa bb cc dd ee" and "ffffffff".
TEXT = "aa bb cc dd ee ffffffff"


def render_narrow(text):
    return render(text, "--width", "20")


@pytest.mark.parametrize(
    "alignment, printed",
    [
        ("left", "aa bb cc dd ee\nffffffff\n"),
        ("right", "      aa bb cc dd ee\n            ffffffff\n"),
        ("center", "   aa bb cc dd ee\n      ffffffff\n"),
        ("justify", "aa   bb   cc  dd  ee\nffffffff\n"),
    ],
)
def test_alignment(alignment, printed):
    assert render_narrow(f".align {alignment}\n{TEXT}") == printed


@pytest.mark.parametrize("word, indent", [("a", 9), ("ab", 9), ("a" * 20, 0)])
def test_center_puts_the_smaller_half_left(word, indent):
    printed = render_narrow(f".align center\n{word}")
    assert printed == " " * indent + word + "\n"


@pytest.mark.parametrize(
    "line, stretched",
    [
        ("a b", "a        b"),
        ("a b c", "a    b   c"),
        ("a b c d", "a  b  c  d"),
        ("a b c de", "a  b  c de"),
        ("abcd efghi", "abcd efghi"),
        ("abc", "abc"),
    ],
)
def test_stretch(line, stretched):
    assert stretch(line, 10) == stretched


def test_justify_leaves_a_single_word_and_the_last_line():
    long_word = "b" * 19
    printed = render_narrow(f".align justify\naa {long_word} c d")
    assert printed == f"aa\n{long_word}\nc d\n"


def test_justify_every_paragraph_keeps_its_own_last_line():
    printed = render_narrow(f".align justify\n{TEXT}\n\n{TEXT}")
    paragraph = "aa   bb   cc  dd  ee\nffffffff\n"
    assert printed == f"{paragraph}\n{paragraph}"


def test_alignment_lasts_until_the_next_one():
    text = "a\n\n.align right\nb\n\nc\n.align left\nd"
    right = " " * 19
    assert render_narrow(text) == f"a\n\n{right}b\n\n{right}c\n\nd\n"


def test_the_later_of_two_directives_counts_and_neither_leaves_a_trace():
    assert render_narrow(".align right\n.align left\na\n.align right") == "a\n"


@pytest.mark.parametrize("alignment", ["right", "center", "justify"])
def test_other_blocks_are_not_affected(alignment):
    text = "# h\n- aa bb cc dd ee ffffffff\n.rule"
    plain = render_narrow(text)
    assert render_narrow(f".align {alignment}\n{text}") == plain


@pytest.mark.parametrize(
    "line",
    [".align", ".align middle", ".align Left", ".align left right"],
)
def test_bad_alignment(line):
    result = run(line, "render")
    assert result.returncode == 1
    assert result.stdout.decode().splitlines() == [
        "line 1: bad argument: .align"
    ]
