"""
What a change does to one file.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property


@dataclass(frozen=True, kw_only=True)
class ChangedBlock:
    """
    Consecutive lines of a file that a change replaces by others.
    """

    first_line: int
    """
    The first of the new lines, counting from one.
    """

    added_line_count: int
    """
    How many new lines there are.
    """

    removed_line_count: int
    """
    How many lines they replace.
    """


@dataclass(frozen=True, kw_only=True)
class FileChange:
    """
    Every block a change replaces in one file; none where it only moves the file.
    """

    blocks: tuple[ChangedBlock, ...] = ()
    """
    The blocks, top to bottom.
    """

    @cached_property
    def lines(self) -> set[int]:
        """
        The lines of the changed file that the change adds or alters.
        """
        return {
            line
            for block in self.blocks
            for line in range(
                block.first_line, block.first_line + block.added_line_count
            )
        }

    @property
    def makes_file_longer(self) -> bool:
        """
        Whether the file has more lines after the change than before it.
        """
        return (
            sum(
                block.added_line_count - block.removed_line_count
                for block in self.blocks
            )
            > 0
        )
