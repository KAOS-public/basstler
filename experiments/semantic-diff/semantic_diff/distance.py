"""
How far one version of a file is from another.
"""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Iterator
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import cached_property
from typing import NamedTuple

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
class LineMatching:
    """
    The longest list of lines two versions share in the same order.
    """

    before: list[str]
    """
    The lines of the one version.
    """

    after: list[str]
    """
    The lines of the other version.
    """

    def pairs(self) -> list[tuple[int, int]]:
        """
        :return: The indexes of the shared lines in both versions.
        """
        shorter = min(len(self.before), len(self.after))
        start = 0
        while start < shorter and self.before[start] == self.after[start]:
            start += 1
        end = 0
        while end < shorter - start and self.before[-1 - end] == self.after[-1 - end]:
            end += 1
        return [
            *((index, index) for index in range(start)),
            *self.pairs_between(start, end),
            *(
                (len(self.before) - left, len(self.after) - left)
                for left in range(end, 0, -1)
            ),
        ]

    def pairs_between(self, start: int, end: int) -> list[tuple[int, int]]:
        """
        :param start: How many equal lines to skip at the start.
        :param end: How many equal lines to skip at the end.
        :return: The indexes of the shared lines between them.
        """
        places: dict[str, list[int]] = {}
        for index in range(len(self.after) - end - 1, start - 1, -1):
            places.setdefault(self.after[index], []).append(index)
        last_places: list[int] = []
        chains: list[MatchChain] = []
        for index in range(start, len(self.before) - end):
            for place in places.get(self.before[index], ()):
                length = bisect_left(last_places, place)
                chain = MatchChain(index, place, chains[length - 1] if length else None)
                last_places[length : length + 1] = [place]
                chains[length : length + 1] = [chain]
        return chains[-1].pairs() if chains else []


class MatchChain(NamedTuple):
    """
    A pair of equal lines after a chain of others.
    """

    before: int
    """
    The index of the line in the one version.
    """

    after: int
    """
    Its index in the other version.
    """

    previous: MatchChain | None
    """
    The chain it continues.
    """

    def pairs(self) -> list[tuple[int, int]]:
        """
        :return: The indexes of every pair of the chain, the first pair first.
        """
        found, chain = [], self
        while chain is not None:
            found.append((chain.before, chain.after))
            chain = chain.previous
        return found[::-1]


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
        The runs of lines that differ, with as few lines in them as can be; blank lines
        never keep two runs apart.
        """
        return tuple(self.found_blocks())

    def found_blocks(self) -> Iterator[LineBlock]:
        """
        :return: The runs of lines between two that both versions hold.
        """
        before, after = (
            [number for number, line in enumerate(lines, 1) if line.strip()]
            for lines in (self.before_lines, self.after_lines)
        )
        matched = LineMatching(
            [self.before_lines[number - 1] for number in before],
            [self.after_lines[number - 1] for number in after],
        ).pairs()
        ends = (len(self.before_lines) + 1, len(self.after_lines) + 1)
        last = last_after = 0
        numbers = [(before[first], after[second]) for first, second in matched]
        for number, number_after in (*numbers, ends):
            block = LineBlock(
                range(last + 1, number), range(last_after + 1, number_after)
            )
            last, last_after = number, number_after
            if any(self.before_lines[one - 1].strip() for one in block.before) or any(
                self.after_lines[one - 1].strip() for one in block.after
            ):
                yield block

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
