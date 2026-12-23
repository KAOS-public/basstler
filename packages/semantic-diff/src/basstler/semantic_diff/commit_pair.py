"""
The two commits a comparison is between, with everything known about each.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
from pathlib import PurePosixPath

from basstler.code_catalogue.commit_modules import CommitModuleReader
from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import CommitRange, FileChange
from basstler.locations import FileSuffix
from basstler.semantic_diff.forms import FormReader, SuccessorMap
from basstler.semantic_diff.import_effects import ImportEffects
from basstler.semantic_diff.load_order import LoadOrder
from basstler.semantic_diff.project_version import ProjectVersion
from basstler.semantic_diff.text_names import TextReach

# %% one commit


@dataclass(frozen=True, eq=False)
class AnalysedCommit:
    """
    One commit, its files read and what importing and reaching into them does.
    """

    version: ProjectVersion
    """
    Its files.
    """

    known_libraries: frozenset[str]
    """
    The libraries the project lives with, as :attr:`LoadOrder.known_libraries`.
    """

    @cached_property
    def reach(self) -> TextReach:
        """
        What it reaches through text.
        """
        return TextReach(self.version)

    @cached_property
    def effects(self) -> ImportEffects:
        """
        Which of its code only defines names.
        """
        return ImportEffects(self.version)

    @cached_property
    def load_order(self) -> LoadOrder:
        """
        What importing its files does.
        """
        return LoadOrder(self.version, self.effects, self.known_libraries)


# %% both commits


@dataclass(frozen=True)
class FilePair:
    """
    One Python file in the two commits.
    """

    base: PurePosixPath | None
    """
    Its path in the base, ``None`` when it is new.
    """

    head: PurePosixPath | None
    """
    Its path in the head, ``None`` when it is removed.
    """


@dataclass(frozen=True, eq=False)
class CommitPair:
    """
    The base and the head of a change.
    """

    changes: CommitRange
    """
    What git says changed.
    """

    base: AnalysedCommit
    """
    The commit the change starts from.
    """

    head: AnalysedCommit
    """
    The commit it ends at.
    """

    successors: SuccessorMap = field(default_factory=SuccessorMap)
    """
    Where the base's files and definitions are in the head.
    """

    @classmethod
    def between(
        cls, git: GitCommandRunner, base_commit: str, head_commit: str
    ) -> CommitPair:
        """
        :param git: The checkout holding both commits.
        :param base_commit: The commit the change starts from.
        :param head_commit: The commit it ends at.
        :return: Both, no definition matched yet.
        """
        base_reader = CommitModuleReader.at_revision(git, base_commit)
        head_reader = CommitModuleReader.at_revision(git, head_commit, base_reader)
        base, head = ProjectVersion(base_reader), ProjectVersion(head_reader)
        libraries = LoadOrder.libraries_of(base)
        return cls(
            CommitRange(git, base_commit, head_commit),
            AnalysedCommit(base, libraries),
            AnalysedCommit(head, libraries),
        )

    @cached_property
    def file_changes(self) -> tuple[FileChange, ...]:
        """
        Every file git says changed.
        """
        return self.changes.file_changes()

    @cached_property
    def python_changes(self) -> tuple[FileChange, ...]:
        """
        The changed Python files, one of which only the base or the head may hold.
        """
        return tuple(
            change
            for change in self.file_changes
            if FileSuffix.PYTHON
            in (change.path.suffix, (change.previous_path or change.path).suffix)
        )

    @cached_property
    def file_pairs(self) -> tuple[FilePair, ...]:
        """
        The changed Python files that parse in each commit holding them.
        """
        pairs: list[FilePair] = []
        for change in self.python_changes:
            base_path = change.previous_path or change.path
            base = base_path if base_path in self.base.version.modules else None
            head = change.path if change.path in self.head.version.modules else None
            if self.is_readable(base_path, change.path) and (base or head):
                pairs.append(FilePair(base, head))
        return tuple(pairs)

    def is_readable(self, base: PurePosixPath, head: PurePosixPath) -> bool:
        """
        :param base: A path in the base.
        :param head: A path in the head.
        :return: Whether neither is a Python file that does not parse.
        """
        return (
            base not in self.base.version.reader.unreadable_files
            and head not in self.head.version.reader.unreadable_files
        )

    @cached_property
    def moved_files(self) -> dict[PurePosixPath, PurePosixPath]:
        """
        The new path of each Python file that moved.
        """
        return {
            pair.base: pair.head
            for pair in self.file_pairs
            if pair.base and pair.head and pair.base != pair.head
        }

    def base_forms(self, file: PurePosixPath, is_lenient: bool = False) -> FormReader:
        """
        :param file: A file of the base.
        :param is_lenient: Whether the spelling of local variables and arguments is
            taken out too.
        :return: What writes its units as the head would have them.
        """
        reach = self.base.reach if is_lenient else None
        return FormReader(self.base.version, file, self.successors, reach)

    def head_forms(self, file: PurePosixPath, is_lenient: bool = False) -> FormReader:
        """
        :param file: A file of the head.
        :param is_lenient: Whether the spelling of local variables and arguments is
            taken out too.
        :return: What writes its units.
        """
        reach = self.head.reach if is_lenient else None
        return FormReader(self.head.version, file, reach=reach)
