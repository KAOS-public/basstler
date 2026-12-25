import pytest

from render import render
from test_directives import assert_text_error
from test_render import run

# Two lines at width 20: "aa bb cc dd ee" and "f" * 10.
WORDS = "aa bb cc dd ee " + "f" * 10


@pytest.mark.parametrize("name, printed", [
    ("left", "aa bb cc dd ee\nffffffffff\n"),
    ("right", "      aa bb cc dd ee\n          ffffffffff\n"),
    ("center", "   aa bb cc dd ee\n     ffffffffff\n"),
    ("justify", "aa   bb   cc  dd  ee\nffffffffff\n"),
])
def test_alignments(name, printed):
    result = run(["render", "--width", "20"], f".align {name}\n{WORDS}\n")
    assert (result.returncode, result.stdout) == (0, printed.encode())


def test_left_is_the_start():
    assert render(WORDS, 20) == render(f".align left\n{WORDS}", 20)


@pytest.mark.parametrize("name, spaces", [("right", 59), ("center", 29)])
def test_default_width_and_odd_free_space(name, spaces):
    assert render(f".align {name}\na") == " " * spaces + "a\n"


@pytest.mark.parametrize("length, indent", [(20, 0), (19, 0), (18, 1), (17, 1)])
def test_left_half_is_the_smaller_one(length, indent):
    word = "a" * length
    assert render(f".align center\n{word}", 20) == " " * indent + word + "\n"


@pytest.mark.parametrize("first, stretched", [
    ("a" * 8 + " " + "b" * 11, "a" * 8 + " " + "b" * 11),
    ("a" * 8 + " " + "b" * 8, "a" * 8 + "    " + "b" * 8),
    ("aaaaa bbbbb ccccc", "aaaaa   bbbbb  ccccc"),
    ("a b c d", "a      b     c     d"),
    ("a" * 12, "a" * 12),
])
def test_justify_line_that_is_not_last(first, stretched):
    last = "z" * 20
    printed = render(f".align justify\n{first}\n{last}", 20)
    assert printed == f"{stretched}\n{last}\n"


def test_justify_keeps_last_line_of_each_paragraph():
    assert render(".align justify\na b\n\nc d", 20) == "a b\n\nc d\n"


def test_justify_cut_word():
    text = ".align justify\na b " + "x" * 25 + " c d"
    printed = "a" + " " * 18 + "b\n" + "x" * 19 + "-\nxxxxxx c d\n"
    assert render(text, 20) == printed


@pytest.mark.parametrize("name", ["right", "center"])
def test_holds_until_the_next_align(name):
    moved = render(f".align {name}\na", 20)
    text = f".align {name}\na\n\na\n# T\na\n.align left\na"
    assert render(text, 20) == f"{moved}\n{moved}\nT\n=\n\n{moved}\na\n"


def test_align_ends_paragraph_and_prints_nothing():
    assert render("a\n.align right\nb", 20) == "a\n\n" + " " * 19 + "b\n"
    assert render(".align right\n.align center") == ""


@pytest.mark.parametrize("name", ["right", "center", "justify"])
def test_other_parts_are_not_affected(name):
    text = "# A b\n## C\n### D\n.rule\n- e f\n  - " + "g " * 20
    assert render(f".align {name}\n{text}", 20) == render(text, 20)


def test_paragraph_above_list_is_aligned():
    text = ".align right\np\n- a"
    assert render(text, 20) == " " * 19 + "p\n\n- a\n"


def test_next_text_starts_at_left_again():
    render(".align right\na")
    assert render("a") == "a\n"


@pytest.mark.parametrize("line", [
    ".align", ".align ", ".align Left", ".align middle", ".align left right",
    ".align leftx",
])
def test_bad_argument(line):
    assert_text_error(line, "line 1: bad argument: .align")


def test_blanks_around_argument():
    assert render(".align\t  right \r\na\r\n", 20) == " " * 19 + "a\n"
