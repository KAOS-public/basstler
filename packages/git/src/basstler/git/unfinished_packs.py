"""
Deleting the pack a stopped fetch leaves half written.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Self

UNFINISHED_PACK_PATTERN = "tmp_pack_*"
"""
The names git gives a pack while it writes it.
"""


@dataclass(frozen=True, kw_only=True)
class UnfinishedPacks:
    """
    The packs git has begun to write in a clone and not finished.
    """

    directory: Path
    """
    Where the clone keeps its packs.
    """

    paths: frozenset[Path]
    """
    The unfinished ones.
    """

    @classmethod
    def in_directory(cls, directory: Path) -> Self:
        """
        :param directory: Where a clone keeps its packs.
        :return: The ones unfinished now.
        """
        return cls(
            directory=directory,
            paths=frozenset(directory.glob(UNFINISHED_PACK_PATTERN)),
        )

    def delete_the_only_one_begun_since(self) -> None:
        """
        Delete the pack begun after these. Git does not say which fetch writes a pack,
        so where several were begun, all stay.
        """
        begun_since = self.in_directory(self.directory).paths - self.paths
        if len(begun_since) == 1:
            for pack in begun_since:
                pack.unlink(missing_ok=True)
