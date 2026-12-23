"""
The Python files a pull request changes, in both versions.
"""

from __future__ import annotations

import codecs
from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePosixPath

from basstler.git.commit_range import CommitRange
from basstler.text_file import UTF_8

from sample import ChangedPath
from semantic_diff.code_base import CodeBase
from semantic_diff.source_file import SourceFile


@dataclass(frozen=True)
class PythonChange:
    """
    The Python files that differ between two commits.
    """

    commits: CommitRange
    """
    The two commits.
    """

    @cached_property
    def paths(self) -> tuple[tuple[PurePosixPath, ...], tuple[PurePosixPath, ...]]:
        """
        The paths of the changed Python files in the base and in the head.
        """
        changes = self.commits.file_changes()
        names = {
            path
            for change in changes
            for path in (change.path, change.previous_path)
            if path is not None and ChangedPath(path).is_python
        }
        before, after = (
            tuple(sorted((names & tree.file_paths) - tree.symbolic_links))
            for tree in (self.commits.base_tree, self.commits.head_tree)
        )
        return before, after

    @cached_property
    def base_files(self) -> dict[PurePosixPath, bytes]:
        """
        The content of each in the base.
        """
        return self.commits.base_tree.contents(self.paths[0])

    @cached_property
    def head_files(self) -> dict[PurePosixPath, bytes]:
        """
        The content of each in the head.
        """
        return self.commits.head_tree.contents(self.paths[1])

    @cached_property
    def unread(self) -> frozenset[PurePosixPath]:
        """
        The files that are not UTF-8 in one version, which no action touches.
        """
        return frozenset(
            path
            for files in (self.base_files, self.head_files)
            for path, content in files.items()
            if codecs.decode(content, UTF_8, "replace").encode(UTF_8) != content
        )

    def code(self, files: dict[PurePosixPath, bytes]) -> CodeBase:
        """
        :param files: The content of the files of one version.
        :return: Those that can be read.
        """
        return CodeBase(
            {
                path: SourceFile(path, content.decode(UTF_8))
                for path, content in files.items()
                if path not in self.unread
            }
        )

    @cached_property
    def base(self) -> CodeBase:
        """
        The code before.
        """
        return self.code(self.base_files)

    @cached_property
    def head(self) -> CodeBase:
        """
        The code after.
        """
        return self.code(self.head_files)

    def content(self, code: CodeBase) -> dict[PurePosixPath, bytes]:
        """
        :param code: A state of the code reached from :attr:`base`.
        :return: The content of all its files, those that cannot be read as in the base.
        """
        return {
            **{
                path: content
                for path, content in self.base_files.items()
                if path in self.unread
            },
            **{path: one.text.encode(UTF_8) for path, one in code.files.items()},
        }


