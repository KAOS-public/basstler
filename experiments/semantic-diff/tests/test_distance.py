"""
How many lines are left between two versions of a file.
"""

from __future__ import annotations

import pytest

from semantic_diff.distance import FileDifference


@pytest.mark.parametrize(
    ("before", "after", "line_count"),
    [
        ("a b c", "a b c", 0),
        ("a b c", "a c", 1),
        ("a b c", "a x c", 2),
        ("a b c d x e", "x a b c d e", 2),
        ("x a x b x c x", "a b c x", 3),
        ("", "a b", 2),
        ("a - b", "a b -", 0),
    ],
)
def test_as_few_lines_as_can_be(before: str, after: str, line_count: int) -> None:
    """
    The lines counted are the fewest any line diff can show; a ``-`` stands for a blank
    line, which is never counted.
    """
    texts = [
        "".join(f"{line.strip('-')}\n" for line in words.split())
        for words in (before, after)
    ]
    assert FileDifference(*texts).distance.lines == line_count
