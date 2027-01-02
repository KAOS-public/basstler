"""
What a session writes each upstream summary from, read for it in one go: the fork pull
request's title and description, its commit subjects and its changed files, each capped.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from basstler.git.base_and_head import BaseAndHead
from basstler.class_property import classproperty
from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import CommitRange, FileChange
from basstler.git.revision import UnresolvedRevision
from basstler.git_subcommand import GitSubcommand
from basstler.github.pull_request_record import (
    PullRequestField,
)
from basstler.github.repository_access import PullRequestReader
from basstler.stack.model import Stack, StackBranch
from basstler.git_option import GitOption

# %% how much a branch changes


@dataclass(frozen=True, kw_only=True)
class ChangeSize:
    """
    How much a branch changes, with only its largest files named.
    """

    files_changed: int
    """
    How many files it changes.
    """

    insertions: int
    """
    Lines added across every file.
    """

    deletions: int
    """
    Lines removed across every file.
    """

    largest_files: tuple[FileChange, ...]
    """
    The files with the most changed lines, largest first.
    """

    @classmethod
    def from_file_changes(
        cls, *, changes: Sequence[FileChange], file_limit: int
    ) -> ChangeSize:
        """
        :param changes: Every file the branch changes.
        :param file_limit: How many of the largest to name.
        :return: The size of the change.
        """
        largest = sorted(changes, key=lambda change: -change.changed_lines)
        return cls(
            files_changed=len(changes),
            insertions=sum(change.insertions for change in changes),
            deletions=sum(change.deletions for change in changes),
            largest_files=tuple(largest[:file_limit]),
        )


# %% one branch's context


@dataclass(frozen=True, kw_only=True)
class PromotionContext:
    """
    Everything one upstream summary is written from.
    """

    pull_request_number: int
    """
    The fork pull request the summary is keyed by.
    """

    branch: str
    """
    The branch to be promoted.
    """

    compared_with: str
    """
    The reference its change is measured against: its parent on the fork, or the
    upstream's base once that parent has landed.
    """

    title: str
    """
    The fork pull request's title.
    """

    description: str
    """
    The fork pull request's description, cut short at the reader's limit.
    """

    commit_subjects: tuple[str, ...]
    """
    The subjects of the branch's own commits, oldest first, merges left out.
    """

    commits_not_listed: int
    """
    How many more commits there are than :attr:`commit_subjects` lists.
    """

    change_size: ChangeSize
    """
    How much the branch changes.
    """


@dataclass(frozen=True, kw_only=True)
class PromotionContextReader:
    """
    Reads the :class:`PromotionContext` of every branch awaiting its upstream link.
    """

    stack: Stack
    """
    The derived stack the branches belong to.
    """

    git: GitCommandRunner
    """
    The checkout whose fork and upstream references the branches are compared in.
    """

    fork: PullRequestReader
    """
    The fork, read for each pull request's title and description.
    """

    file_limit: int = 8
    """
    How many of a branch's largest files to name.
    """

    commit_limit: int = 12
    """
    How many of a branch's commit subjects to list.
    """

    description_limit: int = 1200
    """
    How many characters of a pull request's description to keep.
    """

    @classproperty
    def truncation_marker(cls) -> str:
        """
        What a shortened description ends with.
        """
        return " [...]"

    def read(self) -> list[PromotionContext]:
        """
        :return: The context of every branch awaiting its upstream link, in dependency
            order.
        """
        return [
            self.context_of(branch=branch)
            for branch in self.stack.awaiting_promotion_link()
        ]

    def compared_with(self, *, branch: StackBranch) -> UnresolvedRevision:
        """
        :param branch: A branch to be promoted.
        :return: The reference its change is measured against.
        """
        configuration = self.stack.configuration
        if self.stack.has_landed_upstream(branch_name=branch.parent):
            return configuration.upstream_base_reference
        return configuration.reference_on_fork(name=branch.parent)

    def context_of(self, *, branch: StackBranch) -> PromotionContext:
        """
        :param branch: A branch to be promoted.
        :return: What its upstream summary is written from.
        """
        number = branch.pull_request_number
        pull_request = self.fork.pull_request(number=number)
        compared_with = self.compared_with(branch=branch)
        tip = self.stack.configuration.reference_on_fork(name=branch.name)
        subjects = self.git.run(
            GitSubcommand.LOG,
            GitOption.NO_SHOW_SIGNATURE,
            GitOption.NO_MERGES,
            GitOption.REVERSE,
            GitOption.SUBJECT_FORMAT,
            f"{compared_with}..{tip}",
        ).splitlines()
        commits = CommitRange(
            git=self.git,
            end_commits=BaseAndHead(
                base=self.git.merge_base(first=compared_with, second=tip),
                head=self.git.commit_at(revision=tip),
            ),
        )
        return PromotionContext(
            pull_request_number=number,
            branch=branch.name,
            compared_with=str(compared_with),
            title=str(
                PullRequestField.TITLE.read(record=pull_request, number=number)
                or branch.name
            ),
            description=self.shortened(
                description=str(
                    PullRequestField.BODY.read(record=pull_request, number=number) or ""
                )
            ),
            commit_subjects=tuple(subjects[: self.commit_limit]),
            commits_not_listed=max(len(subjects) - self.commit_limit, 0),
            change_size=ChangeSize.from_file_changes(
                changes=commits.file_changes(), file_limit=self.file_limit
            ),
        )

    def shortened(self, *, description: str) -> str:
        """
        :param description: A pull request's description.
        :return: It, cut at the last whole word within :attr:`description_limit` and
            marked as cut when it was.
        """
        if len(description) <= self.description_limit:
            return description
        kept = description[: self.description_limit].rsplit(maxsplit=1)[0]
        return f"{kept}{self.truncation_marker}"
