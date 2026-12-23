import pytest

from helpers import printed

LETTERS = "abcdefghijklmnopqrstuvwxyz"


def test_cuts_a_word_in_a_paragraph_with_a_hyphen():
    assert printed(f"see {LETTERS} now", width=20) == [
        "see", "abcdefghijklmnopqrs-", "tuvwxyz now"]


@pytest.mark.parametrize("alignment, last", [
    ("right", "         tuvwxyz now"),
    ("center", "    tuvwxyz now"),
    ("justify", "tuvwxyz now"),
])
def test_cuts_a_word_in_an_aligned_paragraph(alignment, last):
    text = f".align {alignment}\n{LETTERS} now"
    assert printed(text, width=20) == ["abcdefghijklmnopqrs-", last]


def test_cuts_a_word_in_a_list_item():
    assert printed(f"+ {LETTERS}", width=20) == [
        "1. abcdefghijklmnop-", "   qrstuvwxyz"]


def test_cuts_a_word_in_a_box():
    assert printed(f".box\n{LETTERS[:10]}\n.end", width=12) == [
        "+----------+",
        "| abcdefg- |",
        "| hij      |",
        "+----------+"]


def test_cuts_a_word_in_columns():
    text = f".columns 2\n{LETTERS[:10]}\n.next\nx\n.end"
    assert printed(text, width=19) == ["abcdefg-   x", "hij"]


def test_adds_no_hyphen_to_shortened_text():
    assert printed(f"# {LETTERS}", width=20) == [
        "abcdefghijklmnopq...", "=" * 20]
