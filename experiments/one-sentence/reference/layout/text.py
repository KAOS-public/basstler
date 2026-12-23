"""Filling words into lines and shortening text that stays on one line."""

from __future__ import annotations

import os

STEP = int(os.environ.get("REFERENCE_STEP", "20"))
"""The number of the last requirement that is in force."""


def fill(words: list[str], room: int) -> list[list[str]]:
    """Distribute words over lines of at most ``room`` characters."""
    lines: list[list[str]] = []
    current: list[str] = []
    length = 0
    for word in words:
        if current and length + 1 + len(word) <= room:
            current.append(word)
            length += 1 + len(word)
            continue
        if current:
            lines.append(current)
        while len(word) > room:
            if STEP >= 14:
                lines.append([word[: room - 1] + "-"])
                word = word[room - 1:]
            else:
                lines.append([word[:room]])
                word = word[room:]
        current = [word]
        length = len(word)
    if current:
        lines.append(current)
    return lines


def hang(marker: str, words: list[str], room: int) -> list[str]:
    """Fill words behind a marker, further lines starting under the first word."""
    filled = fill(words, room - len(marker))
    return [
        (marker if index == 0 else " " * len(marker)) + " ".join(line)
        for index, line in enumerate(filled)
    ]


def shorten(text: str, room: int) -> str:
    """Shorten a text that has to stay on one line."""
    if len(text) <= room:
        return text
    if room <= 3:
        return "." * room
    return text[: room - 3] + "..."


def center(text: str, room: int) -> str:
    """Center a text, the smaller half of the free space on the left."""
    return " " * ((room - len(text)) // 2) + text


def justify(words: list[str], room: int) -> str:
    """Stretch a line of words to the full room."""
    gaps = len(words) - 1
    if gaps == 0:
        return words[0]
    each, extra = divmod(room - sum(map(len, words)), gaps)
    pieces = [
        word + " " * (each + (1 if index < extra else 0))
        for index, word in enumerate(words[:-1])
    ]
    return "".join(pieces) + words[-1]
