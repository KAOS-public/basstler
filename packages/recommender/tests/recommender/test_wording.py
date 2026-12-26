"""
Tests for how texts are cut and begun.
"""

from __future__ import annotations

import pytest

from basstler.recommender.wording import BeginningOfText, FullSentence, SentenceStart


@pytest.mark.parametrize(
    ("words", "text"),
    [
        ("Water the beans", "Water the beans"),
        ("Water the beans and the peas", "Water the beans\u2026"),
    ],
)
def test_a_text_is_cut_after_a_whole_word(words: str, text: str):
    """
    Three words fit, and an ellipsis says that more followed.
    """
    assert BeginningOfText(words=words, most_words=3).text == text


def test_only_the_first_letter_of_a_sentence_changes():
    """
    A month keeps its capital.
    """
    assert SentenceStart(words="due 3 March").text == "Due 3 March"


@pytest.mark.parametrize(
    ("words", "text"),
    [
        ("Water the beans", "Water the beans."),
        ("Is it dry?", "Is it dry?"),
        ("Done.", "Done."),
    ],
)
def test_a_sentence_ends_once(words: str, text: str):
    """
    Whatever mark the words already end in stays.
    """
    assert FullSentence(words=words).text == text
