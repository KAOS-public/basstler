"""
Arguments that change nothing of correct code, for the claims suite.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Pairs:
    """
    Two lists of the same length.
    """

    first: list[int]
    """
    The left items.
    """

    second: list[int]
    """
    The right items.
    """

    def together(self) -> list[tuple[int, int]]:
        """
        :return: The items at the same place in both.
        """
        return list(zip(self.first, self.second, strict=True))


def content(path: Path) -> str:
    """
    :return: The text in the file.
    """
    return path.read_text(encoding="utf-8")
