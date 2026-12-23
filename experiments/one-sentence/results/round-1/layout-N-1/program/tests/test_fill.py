import pytest

from fill import fill, shorten


@pytest.mark.parametrize("text, room, expected", [
    ("abcdef", 6, "abcdef"),
    ("abcdefg", 6, "abc..."),
    ("abcde", 4, "a..."),
    ("abcd", 3, "..."),
    ("abcd", 2, ".."),
    ("abcd", 1, "."),
    ("abcd", 0, ""),
    ("abcd", -1, ""),
    ("ab", 3, "ab"),
])
def test_shortens_a_text_to_its_room(text, room, expected):
    assert shorten(text, room) == expected


@pytest.mark.parametrize("words, expected", [
    (["abcdefgh"], ["abcdefgh"]),
    (["abcdefghi"], ["abcdefg-", "hi"]),
    # What is left after a piece fills the line exactly and is not cut again.
    (["abcdefghijklmno"], ["abcdefg-", "hijklmno"]),
    (["abcdefghijklmnop"], ["abcdefg-", "hijklmn-", "op"]),
    (["ab", "cdefghijkl", "mn", "op"], ["ab", "cdefghi-", "jkl mn", "op"]),
    # A hyphen of the word itself gets no special treatment.
    (["abcdef-hij"], ["abcdef--", "hij"]),
])
def test_marks_every_piece_of_a_cut_word_but_the_last(words, expected):
    assert fill(words, 8) == expected
