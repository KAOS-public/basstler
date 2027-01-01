"""
What a change does to the files meant to judge it: the tests, the checks and their
settings, the rules, and the dependencies.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Self

from basstler.code_rules.exceptions import UnreadableRevisionError
from basstler.code_rules.ruff_rules import PytestPathPattern
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.commit_range import CommitRange, FileChange
from basstler.git.revision import Revision
from basstler.git_option import GitOption
from basstler.git_subcommand import GitSubcommand
from basstler.locations import ProjectLocation, WholeRunLocation, WorkspaceLocation
from basstler.suite_reads import ProbedName

# %% the files that judge a change


class PytestSettingsFile(StrEnum):
    """
    The files that change how tests are collected and run.
    """

    CONFTEST = ProbedName.PYTEST_PLUGINS.value
    PYTEST_INI = ProbedName.PYTEST_INI.value
    HIDDEN_PYTEST_INI = ProbedName.HIDDEN_PYTEST_INI.value
    PYTEST_TOML = ProbedName.PYTEST_TOML.value
    HIDDEN_PYTEST_TOML = ProbedName.HIDDEN_PYTEST_TOML.value
    TOX_INI = ProbedName.TOX_INI.value
    SETUP_CFG = ProbedName.SETUP_CFG.value


class LinterSettingsFile(StrEnum):
    """
    The files that configure a linter or a formatter.
    """

    RUFF = "ruff.toml"
    HIDDEN_RUFF = ".ruff.toml"
    PRE_COMMIT = ".pre-commit-config.yaml"
    EDITOR_CONFIGURATION = ".editorconfig"
    FLAKE8 = ".flake8"
    MYPY = "mypy.ini"
    PYLINT = ".pylintrc"


class AgentInstructionsFile(StrEnum):
    """
    The files stating rules to agents, in any directory.
    """

    AGENTS = ProjectLocation.AGENTS_INSTRUCTIONS.name
    CLAUDE = "CLAUDE.md"
    LOCAL_CLAUDE = ProjectLocation.LOCAL_INSTRUCTIONS.name


class ProtectedKind(StrEnum):
    """
    What a protected file judges a change by.
    """

    TEST = "test"
    """
    A test, its data, or a helper tests share.
    """

    TEST_SETTINGS = "test settings"
    """
    A file changing how tests are collected and run.
    """

    CI = "CI"
    """
    A workflow, or a script workflows run.
    """

    LINTER_SETTINGS = "linter settings"
    """
    The configuration of a linter or formatter.
    """

    CODE_RULES = "code rules"
    """
    The code rules, their checkers, or a project's choice of them.
    """

    AGENT_INSTRUCTIONS = "agent instructions"
    """
    Instructions and settings agents follow.
    """

    PROJECT_SETTINGS = "project settings"
    """
    A ``pyproject.toml``.
    """

    DEPENDENCY_LOCK = "dependency lock"
    """
    The versions that are installed.
    """

    @classmethod
    def classify(cls, *, path: PurePosixPath) -> ProtectedKind | None:
        """
        :param path: A file, from the repository's root.
        :return: What the file judges a change by; none when it does not.
        """
        if path.name in set(PytestSettingsFile):
            return cls.TEST_SETTINGS
        if path.name in set(LinterSettingsFile):
            return cls.LINTER_SETTINGS
        if path.name == ProbedName.PROJECT_SETTINGS:
            return cls.PROJECT_SETTINGS
        if path.name == WorkspaceLocation.LOCK.name:
            return cls.DEPENDENCY_LOCK
        if path.name in set(AgentInstructionsFile) or path.is_relative_to(
            ProjectLocation.CLAUDE_CODE_DIRECTORY.as_posix()
        ):
            return cls.AGENT_INSTRUCTIONS
        if path.name == ProjectLocation.PLAYBOOK.name or path.is_relative_to(
            WorkspaceLocation.CODE_RULES.parent.as_posix()
        ):
            return cls.CODE_RULES
        if path.is_relative_to(
            WholeRunLocation.ACTIONS.as_posix()
        ) or path.is_relative_to(WholeRunLocation.SCRIPTS.as_posix()):
            return cls.CI
        if path.is_relative_to(
            WorkspaceLocation.TEST_SUPPORT.as_posix()
        ) or PytestPathPattern.matches_any_part(parts=path.parts):
            return cls.TEST
        return None


# %% what happened to one


class FileOutcome(StrEnum):
    """
    What a change did to a file.
    """

    ADDED = "added"
    CHANGED = "changed"
    REMOVED = "removed"
    RENAMED = "renamed"


@dataclass(frozen=True, kw_only=True)
class ProtectedChange:
    """
    One change to a file meant to judge the change.
    """

    file: FileChange
    """
    The file's change.
    """

    kind: ProtectedKind
    """
    What the file judges the change by.
    """

    outcome: FileOutcome
    """
    What the change did to the file.
    """

    def render(self) -> str:
        """
        :return: The entry as one line.
        """
        entry = f"{self.outcome} {self.kind}: {self.file.path.as_posix()}"
        if self.file.previous_path is None:
            return entry
        return f"{entry} (was {self.file.previous_path.as_posix()})"


# %% reading them from a change


@dataclass(frozen=True, kw_only=True)
class ProtectedChangeDetector:
    """
    Finds the protected changes between two commits.
    """

    commits: CommitRange
    """
    The commits the change is read from and to.
    """

    @classmethod
    def from_revisions(
        cls, *, git: GitCommandRunner, base: Revision, head: Revision
    ) -> Self:
        """
        :param git: A checkout holding both.
        :param base: What the change is meant to go into.
        :param head: What carries the change.
        :return: A detector of what *head* changes since its merge base with *base*.
        :raises UnreadableRevisionError: When either names no commit.
        :raises GitCommandFailed: When the two share no history.
        """
        top_level = git.run(GitSubcommand.REVISION_PARSE, GitOption.TOP_LEVEL)
        git = replace(git, working_directory=Path(top_level))
        head_commit = cls.read_commit(git=git, revision=head)
        merge_base = git.merge_base(
            first=cls.read_commit(git=git, revision=base), second=head_commit
        )
        return cls(
            commits=CommitRange(
                git=git, base_commit=merge_base, head_commit=head_commit
            )
        )

    @staticmethod
    def read_commit(*, git: GitCommandRunner, revision: Revision) -> GitCommit:
        """
        :return: The commit *revision* names.
        :raises UnreadableRevisionError: When it names none.
        """
        commit = git.commit_or_none(revision=revision)
        if commit is None:
            raise UnreadableRevisionError(revision=revision)
        return commit

    def find_changes(self) -> Iterator[ProtectedChange]:
        """
        :return: Every protected change, in the order git lists the files.
        """
        for file in self.commits.file_changes():
            previous_path = file.previous_path or file.path
            existed = self.commits.base_tree.holds(path=previous_path)
            kind = ProtectedKind.classify(path=previous_path) if existed else None
            if kind is None:
                kind = ProtectedKind.classify(path=file.path)
                # A file that becomes a test only adds to what judges.
                if kind is ProtectedKind.TEST:
                    continue
            if kind is not None:
                yield ProtectedChange(
                    file=file,
                    kind=kind,
                    outcome=self.read_outcome(file=file, existed=existed),
                )

    def read_outcome(self, *, file: FileChange, existed: bool) -> FileOutcome:
        """
        :param existed: Whether the base holds the file.
        :return: What the change did to *file*.
        """
        if not existed:
            return FileOutcome.ADDED
        if file.previous_path is not None:
            return FileOutcome.RENAMED
        if not self.commits.head_tree.holds(path=file.path):
            return FileOutcome.REMOVED
        return FileOutcome.CHANGED
