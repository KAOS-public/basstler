"""
The small project the tests rewrite, as a repository.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from branch_update import OutdatedBranch
from rewrites import CommitSources, KeywordOnlyRewrite

from basstler.git.commands import GitCommandRunner
from basstler.text_file import TextFile

DATASET = Path(__file__).parent / "dataset"
"""
The project's files, a directory for each state of them.
"""


class ProjectState(StrEnum):
    """
    The states the project's files are given in.
    """

    PROJECT = "project"
    """
    What stays the same.
    """

    BEFORE = "before"
    """
    The default branch before the rewrite.
    """

    AFTER = "after"
    """
    The default branch after it.
    """

    BRANCH = "branch"
    """
    What a branch changed before the rewrite.
    """

    BRANCH_AFTER = "branch-after"
    """
    The same change as it has to read after the rewrite.
    """

    UNCLEAR = "unclear"
    """
    A file calling a method of two classes on something of neither for certain.
    """

    @property
    def files(self) -> dict[str, str]:
        """
        The state's files, by path.
        """
        root = DATASET / self
        return {
            path.relative_to(root).as_posix(): TextFile(path=path).read().rstrip("\n")
            for path in sorted(root.rglob("*"))
            if path.is_file() and path.suffix in {".py", ".toml"}
        }


@dataclass(frozen=True, kw_only=True)
class RewrittenProject:
    """
    A repository of three commits: before the rewrite, after it, and a branch from
    before it.
    """

    git: GitCommandRunner
    """
    The repository.
    """

    before: str
    """
    The default branch before the rewrite.
    """

    after: str
    """
    The default branch after it.
    """

    branch: str
    """
    The branch's head.
    """

    @classmethod
    def in_directory(cls, *, directory: Path) -> RewrittenProject:
        """
        :param directory: An empty directory.
        :return: The repository, made there.
        """
        git = GitCommandRunner(working_directory=directory)
        git.run("init", "--quiet")
        git.run("config", "user.name", "Somebody")
        git.run("config", "user.email", "somebody@example.org")
        before = git.commit_files(
            parent=None,
            files=ProjectState.PROJECT.files | ProjectState.BEFORE.files,
            message="Draw shapes",
        )
        return cls(
            git=git,
            before=before,
            after=git.commit_files(
                parent=before,
                files=ProjectState.AFTER.files,
                message="Make every class keyword-only",
            ),
            branch=git.commit_files(
                parent=before, files=ProjectState.BRANCH.files, message="Draw more"
            ),
        )

    @property
    def rewrite(self) -> KeywordOnlyRewrite:
        """
        The rewrite of the default branch.
        """
        return KeywordOnlyRewrite(
            git=self.git, commit=self.after, renaming_commit=self.after
        )

    def outdated_branch(self, *, head: str) -> OutdatedBranch:
        """
        :param head: A branch's head.
        :return: The branch, to be brought up to the rewritten default branch.
        """
        return OutdatedBranch(
            git=self.git, head=head, default_branch=self.after, rewrite=self.rewrite
        )

    def sources_at(self, *, commit: str) -> dict[str, str]:
        """
        :param commit: A commit.
        :return: Its Python files, by path.
        """
        return CommitSources(git=self.git, commit=commit).texts
