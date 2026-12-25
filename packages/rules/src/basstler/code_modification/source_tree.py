"""
A snapshot of the files of a source tree, which actions change without touching disk.
"""

from __future__ import annotations

import os
import stat
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from basstler.code_modification.exceptions import FileChangedSinceReadError

# %% the tree


@dataclass(frozen=True, kw_only=True)
class SourceTree:
    """
    Every file of a tree and its content, by its path relative to the tree's root.
    """

    files: Mapping[Path, bytes]
    """
    The content of each file, by its path relative to the tree's root.
    """

    executable: frozenset[Path] = field(default_factory=frozenset)
    """
    The files of :attr:`files` that are executable.
    """

    @classmethod
    def read(cls, *, root: Path, paths: Iterable[Path]) -> SourceTree:
        """
        :param root: The directory the tree is read from.
        :param paths: The files to read, relative to *root*.
        :return: The tree of those files as *root* holds them.
        """
        paths = tuple(paths)
        return cls(
            files={path: (root / path).read_bytes() for path in paths},
            executable=frozenset(
                path for path in paths if (root / path).stat().st_mode & stat.S_IXUSR
            ),
        )

    @classmethod
    def from_directory(cls, *, root: Path) -> SourceTree:
        """
        :param root: A directory.
        :return: The tree of every file under *root*.
        """
        return cls.read(
            root=root,
            paths=sorted(
                path.relative_to(root) for path in root.rglob("*") if path.is_file()
            ),
        )

    def change_files(
        self,
        *,
        added: Mapping[Path, bytes],
        removed: Iterable[Path] = (),
        executable: Iterable[Path] = (),
    ) -> SourceTree:
        """
        :param added: Files to add or overwrite, with their content.
        :param removed: Files to leave out.
        :param executable: The files of *added* that are executable; a file overwritten
            keeps whether it was.
        :return: This tree with *removed* left out and *added* in place.
        """
        removed_paths = set(removed)
        files = {
            path: content
            for path, content in self.files.items()
            if path not in removed_paths
        }
        return SourceTree(
            files={**files, **added},
            executable=(self.executable - removed_paths) | frozenset(executable),
        )

    def write(self, *, root: Path, previous: SourceTree) -> None:
        """
        Turn the files *previous* describes under *root* into this tree, removing every
        directory that leaves empty; a file both trees hold alike is not touched.

        :param root: The directory *previous* describes.
        :param previous: The tree *root* holds now.
        :raises FileChangedSinceReadError: At the first file to write or remove that
            does not hold what *previous* says; the files before it are changed.
        """
        for path in previous.files.keys() - self.files.keys():
            previous.require_unchanged(root=root, path=path)
            (root / path).unlink()
            for directory in (root / path).parents:
                if directory == root or any(directory.iterdir()):
                    break
                directory.rmdir()
        for path, content in self.files.items():
            if previous.files.get(path) != content:
                previous.require_unchanged(root=root, path=path)
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_bytes(content)
            if (path in self.executable) == (path in previous.executable):
                continue
            mode = (root / path).stat().st_mode
            executable_bits = stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
            if path in self.executable:
                os.chmod(root / path, mode | executable_bits)
            else:
                os.chmod(root / path, mode & ~executable_bits)

    def require_unchanged(self, *, root: Path, path: Path) -> None:
        """
        :param root: The directory this tree was read from.
        :param path: A file relative to *root*, which this tree may lack.
        :raises FileChangedSinceReadError: If *root* does not hold at *path* what this
            tree does.
        """
        location = root / path
        content = location.read_bytes() if location.exists() else None
        if content != self.files.get(path):
            raise FileChangedSinceReadError(path=path)
