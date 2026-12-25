import pytest

from layout import render


def test_example():
    assert render("see abcdefghijklmnopqrstuvwxyz now", 20) == [
        "see", "abcdefghijklmnopqrs-", "tuvwxyz now"]


@pytest.mark.parametrize("length, printed", [
    (20, ["a" * 20]),
    (21, ["a" * 19 + "-", "aa"]),
    (39, ["a" * 19 + "-", "a" * 20]),
    (40, ["a" * 19 + "-", "a" * 19 + "-", "aa"]),
])
def test_cut_only_while_the_rest_is_longer_than_the_line(length, printed):
    assert render("a" * length, 20) == printed


def test_hyphen_of_the_word_stays_before_the_added_one():
    assert render("a" * 18 + "-" + "b" * 5, 20) == [
        "a" * 18 + "--", "bbbbb"]


@pytest.mark.parametrize("alignment, last", [
    ("right", " " * 18 + "aa"),
    ("center", " " * 9 + "aa"),
    ("justify", "aa"),
])
def test_alignments(alignment, last):
    assert render(f".align {alignment}\n" + "a" * 21, 20) == [
        "a" * 19 + "-", last]


def test_columns():
    # Each of the two columns has room for 8 characters.
    assert render(".columns 2\n" + "a" * 9 + "\n.next\nb\n.end", 19) == [
        "aaaaaaa-   b", "aa"]


@pytest.mark.parametrize("text, printed", [
    ("# " + "a" * 21, ["a" * 17 + "...", "=" * 20]),
    (".verbatim\n" + "a" * 21 + "\n.end", ["a" * 21]),
    (".table\n" + "a" * 21 + "\n.end", ["a" * 17 + "...", "-" * 20]),
])
def test_text_that_is_not_filled_gets_no_hyphen(text, printed):
    assert render(text, 20) == printed
