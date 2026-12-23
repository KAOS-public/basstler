"""
The lines of a unit left to read, laid out before and after with a few around them.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher

from basstler.semantic_diff.document import CodeRow, RowKind
from basstler.semantic_diff.units import SourceUnit
from basstler.semantic_diff.verdicts import UnitComparison

# %% one version's lines


@dataclass(frozen=True)
class VersionLines:
    """
    Consecutive lines of one version of a file.
    """

    texts: tuple[str, ...] = ()
    """
    The lines.
    """

    first: int = 1
    """
    The number of the first.
    """

    left: frozenset[int] = frozenset()
    """
    The numbers of those left to read.
    """

    @classmethod
    def of_unit(cls, unit: SourceUnit | None, left: frozenset[int]) -> VersionLines:
        """
        :param unit: A unit, or ``None`` when the version lacks it.
        :param left: Its lines left to read.
        :return: Its lines.
        """
        if unit is None:
            return cls()
        return cls(unit.code_lines, unit.lines.first, left)

    def number(self, position: int) -> int:
        """
        :param position: Where a line is among these.
        :return: Its number in the file.
        """
        return self.first + position

    def is_left(self, position: int) -> bool:
        """
        :param position: Where a line is among these.
        :return: Whether it is left to read.
        """
        return self.number(position) in self.left


# %% both versions side by side


@dataclass(frozen=True)
class CodeRows:
    """
    Lays out two versions of the same lines.
    """

    base: VersionLines
    """
    The earlier version.
    """

    head: VersionLines
    """
    The later one.
    """

    opening: int | None = None
    """
    The number of the head's line that is always shown, as it says what the lines are.
    """

    lines_around: int = 1
    """
    How many proven lines are shown before and after those left to read.
    """

    @classmethod
    def of_comparison(cls, unit: UnitComparison) -> CodeRows:
        """
        :param unit: What is decided about a unit.
        :return: Its two versions.
        """
        return cls(
            VersionLines.of_unit(unit.base, unit.left.base),
            VersionLines.of_unit(unit.head, unit.left.head),
            unit.present.nodes[0].lineno if unit.present.nodes else None,
        )

    def rows(self) -> tuple[CodeRow, ...]:
        """
        :return: The lines left to read among those around them, the others folded.
        """
        return tuple(self.folded(tuple(self.laid_out())))

    def laid_out(self) -> Iterator[CodeRow]:
        """
        :return: Every line left to read, and every other line of the head.
        """
        matcher = SequenceMatcher(
            None,
            [text.strip() for text in self.base.texts],
            [text.strip() for text in self.head.texts],
            autojunk=False,
        )
        for tag, base_start, base_end, head_start, head_end in matcher.get_opcodes():
            if tag != "equal":
                yield from self.left_of_base(range(base_start, base_end))
                yield from self.lines_of_head(range(head_start, head_end))
                continue
            for base, head in zip(
                range(base_start, base_end), range(head_start, head_end), strict=True
            ):
                yield from self.left_of_base((base,))
                number = None if self.base.is_left(base) else self.base.number(base)
                yield from self.lines_of_head((head,), number)

    def left_of_base(self, positions: Sequence[int]) -> Iterator[CodeRow]:
        """
        :param positions: Where some lines are among the base's.
        :return: Those left to read.
        """
        for position in positions:
            if self.base.is_left(position):
                yield CodeRow(
                    RowKind.REMOVED,
                    self.base.texts[position],
                    base_line=self.base.number(position),
                )

    def lines_of_head(
        self, positions: Sequence[int], base_line: int | None = None
    ) -> Iterator[CodeRow]:
        """
        :param positions: Where some lines are among the head's.
        :param base_line: The number of the base's line with the same text, ``None``
            when it has none or it is left to read itself.
        :return: Each, as left to read or not.
        """
        for position in positions:
            is_left = self.head.is_left(position)
            yield CodeRow(
                RowKind.ADDED if is_left else RowKind.SAME,
                self.head.texts[position],
                base_line=None if is_left else base_line,
                head_line=self.head.number(position),
            )

    def folded(self, rows: Sequence[CodeRow]) -> Iterator[CodeRow]:
        """
        :param rows: Rows, in order.
        :return: The same, each run of lines far from any left to read as one row.
        """
        changed = [
            position
            for position, row in enumerate(rows)
            if row.kind is not RowKind.SAME
        ]
        near = {
            position + distance
            for position in changed
            for distance in range(-self.lines_around, self.lines_around + 1)
        }
        count = 0
        for position, row in enumerate(rows):
            is_shown = position in near or (
                row.head_line is not None and row.head_line == self.opening
            )
            if not is_shown:
                count += bool(row.text.strip())
                continue
            if count:
                yield CodeRow(RowKind.FOLDED, folded_lines=count)
                count = 0
            yield row
        if count:
            yield CodeRow(RowKind.FOLDED, folded_lines=count)
