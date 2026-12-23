"""
How far one version of a file is from another.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import cached_property

from semantic_diff.source_file import code_tokens


@dataclass(frozen=True, order=True)
class Distance:
    """
    What a line diff between two versions still shows, compared by lines first.
    """

    lines: int = 0
    """
    The lines removed and added that hold more than white space.
    """

    tokens: int = 0
    """
    The words and signs removed and added inside those lines.
    """

    def __add__(self, other: Distance) -> Distance:
        """
        :param other: What is left elsewhere.
        :return: Both together.
        """
        return Distance(self.lines + other.lines, self.tokens + other.tokens)


@dataclass(frozen=True)
class LineBlock:
    """
    Lines of one version replaced by lines of another.
    """

    before: range
    """
    The numbers of the lines replaced, counted from one.
    """

    after: range
    """
    The numbers of the lines put there.
    """


@dataclass(frozen=True)
class FileDifference:
    """
    The lines two versions of a file hold differently.
    """

    before: str
    """
    The one version, empty for a missing file.
    """

    after: str
    """
    The other version, empty for a missing file.
    """

    @cached_property
    def before_lines(self) -> list[str]:
        """
        The lines of :attr:`before`.
        """
        return self.before.split("\n")

    @cached_property
    def after_lines(self) -> list[str]:
        """
        The lines of :attr:`after`.
        """
        return self.after.split("\n")

    @cached_property
    def blocks(self) -> tuple[LineBlock, ...]:
        """
        The runs of lines that differ.
        """
        return tuple(self.found_blocks())

    def found_blocks(self) -> Iterator[LineBlock]:
        """
        :return: The runs of lines that differ, the equal start and end skipped first.
        """
        before, after = self.before_lines, self.after_lines
        shorter = min(len(before), len(after))
        start = 0
        while start < shorter and before[start] == after[start]:
            start += 1
        end = 0
        while end < shorter - start and before[-1 - end] == after[-1 - end]:
            end += 1
        matcher = SequenceMatcher(
            None,
            before[start : len(before) - end],
            after[start : len(after) - end],
            autojunk=False,
        )
        for tag, first, last, other_first, other_last in matcher.get_opcodes():
            if tag != "equal":
                yield LineBlock(
                    range(start + first + 1, start + last + 1),
                    range(start + other_first + 1, start + other_last + 1),
                )

    @cached_property
    def distance(self) -> Distance:
        """
        What is left between the two versions.
        """
        total = Distance()
        for block in self.blocks:
            removed = [self.before_lines[number - 1] for number in block.before]
            added = [self.after_lines[number - 1] for number in block.after]
            lines = sum(bool(line.strip()) for line in (*removed, *added))
            before_tokens = code_tokens("\n".join(removed))
            after_tokens = code_tokens("\n".join(added))
            matcher = SequenceMatcher(None, before_tokens, after_tokens, autojunk=False)
            kept = (
                sum(match.size for match in matcher.get_matching_blocks())
                if len(before_tokens) * len(after_tokens) < 4_000_000
                else 0
            )
            total += Distance(lines, len(before_tokens) + len(after_tokens) - 2 * kept)
        return total
