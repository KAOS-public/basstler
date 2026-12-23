"""
Which pull requests below a stacked one its own change needs by name, whatever git says.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePosixPath

from basstler.git.commit import GitCommit
from basstler.unstack.placement import MissingUse
from basstler.unstack.python_uses import Use
from basstler.unstack.stacked_change import StackedChange
from basstler.unstack.used_names import FileUsesReader, SourceFile


@dataclass(frozen=True, kw_only=True)
class NamedNeed:
    """
    One pull request below that brings something the own change builds on.
    """

    change: StackedChange
    """
    The pull request below.
    """

    changed_paths: tuple[PurePosixPath, ...]
    """
    The files it adds that the own change goes on to change.
    """

    uses: tuple[MissingUse, ...]
    """
    What it declares that the own change newly uses.
    """


@dataclass(frozen=True, kw_only=True)
class NamedNeedSearch:
    """
    Finds what one own change uses that the start of its stack lacks.
    """

    change: StackedChange
    """
    The pull request, with those below it as its branch holds them.
    """

    reader: FileUsesReader
    """
    Reads what files use.
    """

    @property
    def needs(self) -> tuple[NamedNeed, ...]:
        """
        The pull requests below it needs by name, the bottom one first.
        """
        found = (
            NamedNeed(
                change=lower,
                changed_paths=tuple(
                    sorted(self.lacking_paths & self._paths_added_by(change=lower))
                ),
                uses=tuple(
                    lack
                    for lack in self.lacking_uses
                    if self.reader.brings(own_change=lower.own_change, use=lack.use)
                ),
            )
            for lower in self.change.below
        )
        return tuple(need for need in found if need.changed_paths or need.uses)

    @cached_property
    def lacking_paths(self) -> frozenset[PurePosixPath]:
        """
        The files the own change changes that only those below brought.
        """
        return (
            self.change.own_change.paths
            & self._paths_at(commit=self.change.own_change.base_commit)
        ) - self._paths_at(commit=self.change.start)

    @cached_property
    def lacking_uses(self) -> tuple[MissingUse, ...]:
        """
        What a changed file uses that it did not use before, and that those below
        brought.
        """
        own_change = self.change.own_change
        base = self.reader.uses_of(commit=own_change.base_commit)
        start = self.reader.uses_of(commit=self.change.start)
        users: dict[Use, list[PurePosixPath]] = {}
        for path, uses in self._newly_used().items():
            for use in uses:
                if base.declares(use=use) and not start.declares(use=use):
                    users.setdefault(use, []).append(path)
        return tuple(
            MissingUse(use=use, paths=tuple(sorted(users[use])))
            for use in sorted(users, key=str)
        )

    def _newly_used(self) -> dict[PurePosixPath, frozenset[Use]]:
        """
        :return: By file the own change changes, what it uses only since.
        """
        own_change = self.change.own_change
        before = self._files_at(commit=own_change.base_commit)
        after = self._files_at(commit=own_change.head_commit)
        return {
            change.path: self._used_in(file=after.get(change.path))
            - self._used_in(file=before.get(change.previous_path or change.path))
            for change in own_change.changed_files
        }

    def _used_in(self, *, file: SourceFile | None) -> frozenset[Use]:
        """
        :param file: A file, ``None`` where a commit lacks it.
        :return: What it uses.
        """
        return frozenset() if file is None else self.reader.read(file=file).used

    def _files_at(self, *, commit: GitCommit) -> dict[PurePosixPath, SourceFile]:
        """
        :param commit: A commit.
        :return: Its files, each by its path.
        """
        return {file.path: file for file in self.reader.uses_of(commit=commit).files}

    def _paths_at(self, *, commit: GitCommit) -> frozenset[PurePosixPath]:
        """
        :param commit: A commit.
        :return: The paths of its files.
        """
        return frozenset(self._files_at(commit=commit))

    def _paths_added_by(self, *, change: StackedChange) -> frozenset[PurePosixPath]:
        """
        :param change: A pull request below.
        :return: The files only its own change brings.
        """
        own_change = change.own_change
        return self._paths_at(commit=own_change.head_commit) - self._paths_at(
            commit=own_change.base_commit
        )
