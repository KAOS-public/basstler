"""
A pull request's changes since a commit, told apart into those merges of its base branch
made and those it made itself.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum

from basstler.git.base_and_head import BaseAndHead
from basstler.git.commit_range import CommitRange, FileVersions
from basstler.github.pull_request_changes import PullRequestChanges


class SeparationCommitMessage(StrEnum):
    """
    The messages of the commits the separation makes.
    """

    REVIEWED_ON_BASE = "Merge the base branch into the reviewed commit"
    """
    Of the commit merging the commit the changes are read from with the base branch.
    """


# %% the separated changes


@dataclass(frozen=True, kw_only=True)
class SeparatedChanges:
    """
    A pull request's changes, told apart into those merges of its base branch made and
    those it made itself.
    """

    merged: tuple[FileVersions, ...]
    """
    The files only merges of the base branch changed.
    """

    own: PullRequestChanges
    """
    The pull request's own changes to every other file.
    """


# %% detection


@dataclass(frozen=True, kw_only=True)
class BaseBranchMergeDetection:
    """
    Tells the files merges of a pull request's base branch changed from those it changed
    itself since the commit its changes are read from.
    """

    def separate(self, *, changes: PullRequestChanges) -> SeparatedChanges:
        """
        :param changes: A pull request and the files it changes since a commit.
        :return: Its files, its own changes read from that commit merged with its
            current merge base; every change its own when read from its merge base.
        """
        git = changes.commits.git
        start = changes.commits.end_commits.base
        head = changes.commits.end_commits.head
        base_branch = changes.pull_request.tips.base.commit
        merge_base = git.merge_base(first=base_branch, second=head)
        if start == merge_base:
            return SeparatedChanges(merged=(), own=changes)
        reviewed_on_base = git.merge_commit(
            first=start,
            second=merge_base,
            message=SeparationCommitMessage.REVIEWED_ON_BASE,
        )
        own_commits = CommitRange(
            git=git,
            end_commits=BaseAndHead(base=reviewed_on_base, head=head),
        )
        own_versions = {
            file.path: file
            for file in own_commits.file_versions(
                paths=frozenset(file.path for file in changes.files)
            )
        }
        own_change_at_start = CommitRange(
            git=git,
            end_commits=BaseAndHead(
                base=git.merge_base(first=base_branch, second=start), head=start
            ),
        )
        own_change = CommitRange(
            git=git,
            end_commits=BaseAndHead(base=merge_base, head=head),
        )
        merged: list[FileVersions] = []
        own: list[FileVersions] = []
        for file in changes.files:
            if file.path not in reviewed_on_base.conflicted_paths:
                (own if file.path in own_versions else merged).append(
                    own_versions.get(file.path, file)
                )
            elif (
                file.previous_path is None
                and not file.is_binary
                and own_change.edited_lines(path=file.path)
                == own_change_at_start.edited_lines(path=file.path)
            ):
                merged.append(file)
            else:
                own.append(file)
        return SeparatedChanges(
            merged=tuple(merged),
            own=replace(changes, commits=own_commits, files=tuple(own)),
        )
