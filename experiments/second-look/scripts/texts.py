"""Pieces of code and of differences that the prompts show."""

from __future__ import annotations

import difflib


def around(text: str, line: str, most_lines: int) -> str:
    """:return: The lines of a text around the first one that equals the given line once blanks are cut."""
    lines = text.splitlines()
    wanted = line.strip()
    place = next((n for n, one in enumerate(lines) if one.strip() == wanted), 0)
    first = max(0, place - most_lines // 2)
    return "\n".join(lines[first : first + most_lines])


def difference(before: str, after: str, line: str, most_characters: int) -> str:
    """:return: The unified difference of two texts, cut to the part around a line when it is too long."""
    full = "\n".join(
        difflib.unified_diff(
            before.splitlines(), after.splitlines(), "before", "after", lineterm="", n=4
        )
    )
    if len(full) <= most_characters:
        return full or "(no difference)"
    place = max(full.find(line.strip()), 0)
    first = max(0, place - most_characters // 2)
    return f"(cut)\n{full[first : first + most_characters]}\n(cut)"
