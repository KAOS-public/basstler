import pytest

from errors import TextError
from render import render


def printed(alignment, text):
    return render(f".align {alignment}\n{text}", width=20)


@pytest.mark.parametrize("alignment, line", [
    ("left", "abc"),
    ("right", " " * 17 + "abc"),
    ("center", " " * 8 + "abc"),
    ("justify", "abc"),
])
def test_places_a_line(alignment, line):
    assert printed(alignment, "abc") == line + "\n"


@pytest.mark.parametrize("word, indent", [("ab", 9), ("a", 9), ("x" * 19, 0)])
def test_center_puts_the_smaller_half_on_the_left(word, indent):
    assert printed("center", word) == " " * indent + word + "\n"


@pytest.mark.parametrize("alignment", ["left", "right", "center", "justify"])
def test_keeps_a_line_of_the_full_width(alignment):
    assert printed(alignment, "x" * 20) == "x" * 20 + "\n"


@pytest.mark.parametrize("alignment, indent", [("right", 16), ("center", 8)])
def test_places_every_line(alignment, indent):
    word = "x" * 20
    assert printed(alignment, f"{word} abcd") == (
        f"{word}\n{' ' * indent}abcd\n")


@pytest.mark.parametrize("line, justified", [
    ("aa bb cc dd ee", "aa   bb   cc  dd  ee"),
    ("aaaa bbbb", "aaaa" + " " * 12 + "bbbb"),
    ("aaaa bbbb cccc", "aaaa    bbbb    cccc"),
    ("a" * 9 + " " + "b" * 10, "a" * 9 + " " + "b" * 10),
    ("abc", "abc"),
])
def test_justifies_all_lines_but_the_last(line, justified):
    last = "z" * 19
    assert printed("justify", f"{line} {last} y") == (
        f"{justified}\n{last}\ny\n")


def test_justify_leaves_the_last_line():
    text = "a" * 10 + " " + "b" * 9 + " c d"
    assert printed("justify", text) == f"{'a' * 10} {'b' * 9}\nc d\n"


def test_justifies_the_rest_of_a_cut_word():
    text = "x" * 23 + " b " + "c" * 20
    assert printed("justify", text).splitlines() == [
        "x" * 19 + "-", "xxxx" + " " * 15 + "b", "c" * 20,
    ]


def test_lasts_until_the_next_align_and_starts_as_left():
    text = "a\n.align right\nb\n\nc\n.align left\nd"
    right = " " * 19
    assert render(text, width=20) == f"a\n\n{right}b\n\n{right}c\n\nd\n"


def test_does_not_carry_over_to_the_next_text():
    render(".align right", width=20)
    assert render("a", width=20) == "a\n"


def test_prints_nothing_itself():
    assert render(".align right\n.align center") == ""


def test_affects_only_paragraphs():
    text = "# T\n- i\n.rule"
    assert printed("right", text) == render(text, width=20)


@pytest.mark.parametrize("argument", [
    "", " middle", " Right", " left right", " lef",
])
def test_bad_argument(argument):
    with pytest.raises(TextError) as caught:
        render(f"a\n.align{argument}")
    assert str(caught.value) == "line 2: bad argument: .align"
