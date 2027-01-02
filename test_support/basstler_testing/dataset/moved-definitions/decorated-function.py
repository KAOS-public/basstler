from __future__ import annotations


@staticmethod
def count_words(text: str) -> int:
    """
    Count the words of a text.
    """
    words = text.split()

    return len(words)
