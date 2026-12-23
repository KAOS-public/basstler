"""
A module of the example.
"""

from __future__ import annotations


def main(words: list[str], *, quiet: bool) -> int:
    """
    Run the command unless it is to stay quiet, and say how many words it was given.
    """
    if quiet:
        return 0
    print(len(words))
    for number, word in enumerate(words):
        print(number, word)
    try:
        text = "\n".join(word.strip() for word in words)
        print(text, len(text))
    except OSError as failure:
        print(f"failed: {failure}")
        return 1
    print("done")
    return 0
