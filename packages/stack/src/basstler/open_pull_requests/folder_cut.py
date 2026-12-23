"""
Where a change too long to be read at once can be cut.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import PurePosixPath

from basstler.open_pull_requests.wording import NamedFew

# %% one part


@dataclass(frozen=True, kw_only=True)
class ChangePart:
    """
    Neighbouring files and folders of a change that are read together.
    """

    folders: tuple[PurePosixPath, ...]
    """
    The files and folders, by path.
    """

    line_count: int
    """
    How many lines the change has in them.
    """

    def __str__(self) -> str:
        """
        :return: The folder all of it is in, what of that folder belongs to it, and its
            length.
        """
        length = f"({self.line_count:,} lines)"
        if len(self.folders) == 1:
            return f"{self.folders[0].as_posix()} {length}"
        around = next(
            parent
            for parent in self.folders[0].parents
            if all(folder.is_relative_to(parent) for folder in self.folders)
        )
        names = NamedFew(
            names=tuple(
                folder.relative_to(around).as_posix() for folder in self.folders
            )
        )
        if not around.parts:
            return f"{names} {length}"
        return f"{around.as_posix()}: {names} {length}"

    def joined(self, *, other: ChangePart) -> ChangePart:
        """
        :param other: Another part of the change.
        :return: Both as one part.
        """
        return ChangePart(
            folders=self.folders + other.folders,
            line_count=self.line_count + other.line_count,
        )


# %% the cut


@dataclass(frozen=True, kw_only=True)
class FolderCut:
    """
    A cut of a change along its folders, into parts no longer than wanted where the
    folders allow it.
    """

    changed_lines: Mapping[PurePosixPath, int]
    """
    How many lines are changed in each file.
    """

    longest_part: int
    """
    How many lines a part should have at most; a longer file stays one part.
    """

    @property
    def parts(self) -> tuple[ChangePart, ...]:
        """
        The parts, by path.
        """
        return self._parts_below(folder=PurePosixPath("."), files=self.changed_lines)

    def _parts_below(
        self, *, folder: PurePosixPath, files: Mapping[PurePosixPath, int]
    ) -> tuple[ChangePart, ...]:
        """
        :param folder: A folder or file.
        :param files: The changed lines of the files at or below it.
        :return: It as one part when short enough, otherwise what is directly below it,
            neighbours joined while they stay short enough.
        """
        whole = ChangePart(folders=(folder,), line_count=sum(files.values()))
        if whole.line_count <= self.longest_part or folder in files:
            return (whole,)
        depth = len(folder.parts) + 1
        below: dict[PurePosixPath, dict[PurePosixPath, int]] = {}
        for path in sorted(files):
            child = PurePosixPath(*path.parts[:depth])
            below.setdefault(child, {})[path] = files[path]
        parts: list[ChangePart] = []
        for child, child_files in below.items():
            for part in self._parts_below(folder=child, files=child_files):
                if parts and (
                    parts[-1].line_count + part.line_count <= self.longest_part
                ):
                    parts[-1] = parts[-1].joined(other=part)
                else:
                    parts.append(part)
        return tuple(parts)
