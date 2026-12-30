"""
A module binding names again inside a loop and over a parameter.
"""

from __future__ import annotations


def count_characters(text: str) -> int:
    """
    A loop variable overwritten inside its loop, and a loop rebinding a parameter.
    """
    total = 0
    for line in text.splitlines():
        line = line.strip()  # violation
        total += len(line)
    for text in ("a", "b"):  # violation
        total += len(text)
    return total
