import pytest

from bullets import BulletList, Item
from paragraphs import split_paragraphs


@pytest.mark.parametrize("text", ["", "\n", " \t \n\n\t"])
def test_text_without_words_has_no_paragraphs(text):
    assert split_paragraphs(text) == []


def test_neighbouring_lines_form_one_paragraph():
    assert split_paragraphs(" one\ttwo \nthree\n") == [["one", "two", "three"]]


def test_blank_lines_separate_paragraphs():
    assert split_paragraphs("\none\n \t\n\ntwo\n\n") == [["one"], ["two"]]


def test_windows_line_ends_are_line_ends():
    assert split_paragraphs("one\r\ntwo\r\n\r\nthree") == [
        ["one", "two"],
        ["three"],
    ]


def test_item_ends_the_paragraph_and_the_item_before_it():
    assert split_paragraphs("intro\n- one\ngoes on\n  - two\n   - not one") == [
        ["intro"],
        BulletList([
            Item(1, ["one", "goes", "on"]),
            Item(2, ["two", "-", "not", "one"]),
        ]),
    ]


def test_blank_line_ends_a_list():
    assert split_paragraphs("- one\n \t\n- two\n\nthree") == [
        BulletList([Item(1, ["one"])]),
        BulletList([Item(1, ["two"])]),
        ["three"],
    ]
