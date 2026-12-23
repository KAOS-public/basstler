import pytest

from render import render


def test_joins_neighbouring_lines_with_single_spaces():
    assert render("  one \t two\t\nthree  \n") == "one two three\n"


@pytest.mark.parametrize("line_end", ["\n", "\r\n", "\r"])
def test_accepts_any_line_end(line_end):
    text = line_end.join(["a", "b", "", "c"])
    assert render(text) == "a b\n\nc\n"


def test_prints_one_empty_line_between_paragraphs():
    assert render("\n\none\n \t\n\n\ntwo\n\n") == "one\n\ntwo\n"


@pytest.mark.parametrize("text", ["", "\n", "  \t \n\n \n"])
def test_prints_nothing_without_words(text):
    assert render(text) == ""


def test_fills_a_line_up_to_exactly_60_characters():
    first, second = "a" * 30, "b" * 29
    assert render(f"{first} {second}") == f"{first} {second}\n"


def test_wraps_the_word_that_would_make_61_characters():
    first, second = "a" * 30, "b" * 30
    assert render(f"{first} {second}") == f"{first}\n{second}\n"


def test_keeps_a_word_of_60_characters_whole():
    word = "x" * 60
    assert render(f"a {word} b") == f"a\n{word}\nb\n"


def test_long_word_starts_a_new_line_and_next_words_follow_the_rest():
    text = "a " + "x" * 130 + " b"
    expected = ["a", "x" * 59 + "-", "x" * 59 + "-", "x" * 12 + " b"]
    assert render(text).splitlines() == expected


def test_long_word_that_is_a_multiple_of_the_width():
    text = "x" * 120 + " b"
    assert render(text).splitlines() == ["x" * 59 + "-", "x" * 59 + "-", "xx b"]


def test_does_not_break_at_hyphens():
    word = "b" * 20 + "-" + "c" * 20
    assert render("a" * 30 + " " + word) == "a" * 30 + f"\n{word}\n"


@pytest.mark.parametrize("text, expected", [
    ("# One", "One\n===\n"),
    ("## Two", "Two\n---\n"),
    ("### Three", "Three\n"),
    ("#\t  A \t title  \t", "A title\n=======\n"),
    ("# #", "#\n=\n"),
])
def test_prints_a_heading(text, expected):
    assert render(text) == expected


@pytest.mark.parametrize("line", [
    "#", "# ", "##\t \t", "#x", "#### x", " # x", "\t# x", "x # y",
])
def test_other_lines_with_a_hash_are_ordinary_text(line):
    expected = " ".join(["a", *line.split(), "b"]) + "\n"
    assert render(f"a\n{line}\nb") == expected


def test_heading_ends_a_paragraph_and_the_next_line_starts_anew():
    assert render("a\n### T\nb") == "a\n\nT\n\nb\n"


@pytest.mark.parametrize("gap", ["\n", "\n\n \t\n\n"])
def test_one_empty_line_separates_neighbouring_headings(gap):
    assert render(f"# A{gap}## B") == "A\n=\n\nB\n-\n"


def test_keeps_a_title_as_long_as_the_width():
    title = "x" * 20
    assert render(f"# {title}", width=20) == f"{title}\n{'=' * 20}\n"


@pytest.mark.parametrize("marks, underline", [
    ("#", "=" * 20), ("##", "-" * 20), ("###", None),
])
def test_shortens_a_title_longer_than_the_width(marks, underline):
    lines = render(f"{marks} " + "x" * 21, width=20).splitlines()
    assert lines == ["x" * 17 + "..."] + ([underline] if underline else [])
