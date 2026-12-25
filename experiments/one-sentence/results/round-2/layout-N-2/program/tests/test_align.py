import pytest

from test_render import rendered, run


def rendered_narrow(text):
    result = run(text, "render", "--width", "20")
    assert result.returncode == 0
    return result.stdout


# Fills a line of 20 with `aa bb cc dd ee`, then one with the rest.
TWO_LINES = "aa bb cc dd ee ffffff g"


@pytest.mark.parametrize("name, printed", [
    ("left", "aa bb cc dd ee\nffffff g\n"),
    ("right", "      aa bb cc dd ee\n            ffffff g\n"),
    ("center", "   aa bb cc dd ee\n      ffffff g\n"),
    ("justify", "aa   bb   cc  dd  ee\nffffff g\n"),
])
def test_alignment(name, printed):
    assert rendered_narrow(f".align {name}\n{TWO_LINES}") == printed


@pytest.mark.parametrize("word, spaces", [
    ("a" * 20, 0), ("a" * 19, 0), ("a" * 18, 1), ("a" * 17, 1), ("a", 9),
])
def test_center_puts_smaller_half_left(word, spaces):
    printed = rendered_narrow(f".align center\n{word}")
    assert printed == " " * spaces + word + "\n"


def test_right_uses_the_default_width():
    assert rendered(".align right\na") == " " * 59 + "a\n"


def test_justify_leaves_line_with_single_word():
    word = "b" * 19
    assert rendered_narrow(f".align justify\na {word} c") == f"a\n{word}\nc\n"


def test_justify_leaves_last_line_of_each_paragraph():
    text = ".align justify\na b\n\nc d"
    assert rendered_narrow(text) == "a b\n\nc d\n"


def test_justify_with_cut_word():
    text = f".align justify\n{'x' * 22} b {'c' * 18}"
    assert rendered_narrow(text) == (
        f"{'x' * 19}-\nxxx{' ' * 16}b\n{'c' * 18}\n"
    )


def test_alignment_holds_until_the_next_one():
    text = "a\n.align right\nb\n\nc\n.align left\nd"
    pad = " " * 19
    assert rendered_narrow(text) == f"a\n\n{pad}b\n\n{pad}c\n\nd\n"


def test_other_blocks_are_not_affected():
    text = ".align right\n# h\n- i\n.rule"
    assert rendered_narrow(text) == f"h\n=\n\n- i\n\n{'-' * 20}\n"


def test_alignment_holds_beyond_other_blocks():
    text = ".align right\n# h\n\na"
    assert rendered_narrow(text) == f"h\n=\n\n{' ' * 19}a\n"


@pytest.mark.parametrize("text", [
    ".align right", ".align left\n.align center\n",
])
def test_alignment_alone_prints_nothing(text):
    assert rendered(text) == ""


def test_alignment_ends_list_and_leaves_no_empty_line():
    text = "- a\n.align left\n.align justify\n- b"
    assert rendered(text) == "- a\n\n- b\n"


def test_blanks_around_argument_are_ignored():
    assert rendered_narrow(".align \t right \na") == " " * 19 + "a\n"


@pytest.mark.parametrize("line", [
    ".align", ".align ", ".align Right", ".align middle",
    ".align left right", ".align cen ter",
])
def test_bad_argument(line):
    result = run(f"a\n{line}", "render")
    assert result.returncode == 1
    assert result.stdout == "line 2: bad argument: .align\n"
