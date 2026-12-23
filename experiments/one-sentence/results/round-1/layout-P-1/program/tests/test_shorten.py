import pytest

from shorten import shorten


@pytest.mark.parametrize("text, room, printed", [
    ("abcdef", 6, "abcdef"),
    ("abcdefg", 6, "abc..."),
    ("abcde", 4, "a..."),
    ("abcd", 3, "..."),
    ("abcd", 2, ".."),
    ("abcd", 1, "."),
    ("abcd", 0, ""),
    ("ab", 3, "ab"),
    ("", 0, ""),
])
def test_text_is_shortened_to_its_room(text, room, printed):
    assert shorten(text, room) == printed
