import pytest

from fill import fill


def test_no_words_give_no_lines():
    assert fill([], 10) == []


def test_line_may_be_exactly_full():
    assert fill(["abcd", "efghi"], 10) == ["abcd efghi"]


def test_word_that_does_not_fit_starts_a_new_line():
    assert fill(["abcd", "efghij"], 10) == ["abcd", "efghij"]


@pytest.mark.parametrize("length, pieces", [
    (10, ["x" * 10]),
    (11, ["x" * 9 + "-", "xx"]),
    (18, ["x" * 9 + "-", "x" * 9]),
    (19, ["x" * 9 + "-", "x" * 10]),
    (20, ["x" * 9 + "-", "x" * 9 + "-", "xx"]),
    (28, ["x" * 9 + "-", "x" * 9 + "-", "x" * 10]),
])
def test_long_word_is_cut(length, pieces):
    assert fill(["x" * length], 10) == pieces


def test_cut_word_keeps_every_character_in_order():
    assert fill(["abcdefghij"], 4) == ["abc-", "def-", "ghij"]


def test_hyphens_of_the_word_stay():
    assert fill(["abcdefgh-ij"], 10) == ["abcdefgh--", "ij"]


def test_long_word_starts_on_a_new_line():
    assert fill(["a", "x" * 12], 10) == ["a", "x" * 9 + "-", "xxx"]


def test_next_words_follow_the_rest_of_a_long_word():
    words = ["x" * 12, "abc", "defg"]
    assert fill(words, 10) == ["x" * 9 + "-", "xxx abc", "defg"]


def test_nothing_follows_a_full_last_piece():
    assert fill(["x" * 19, "a"], 10) == ["x" * 9 + "-", "x" * 10, "a"]
