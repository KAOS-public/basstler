"""
Merging pull requests onto a base one after another, touching no branch and no working
tree.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePosixPath

from basstler.git.command_options import GitOption
from basstler.git.commands import MergeCommit
from basstler.git.commit import GitCommit
from basstler.git.remote import Remote

# %% what is merged


class LandingReference(StrEnum):
    """
    Where a landing keeps what it fetched, so it moves no branch and no remote-tracking
    branch.
    """

    DIRECTORY = "refs/basstler/landing"
    """
    The namespace of every reference below.
    """

    BASE = f"{DIRECTORY}/base"
    """
    The branch landed on.
    """

    HEADS = f"{DIRECTORY}/pull-requests"
    """
    The namespace of each pull request's head, by its number.
    """


@dataclass(frozen=True, kw_only=True)
class PullRequestHead(GitCommit):
    """
    The commit a pull request's branch is at.
    """

    pull_request_number: int
    """
    The pull request's number.
    """

    @staticmethod
    def remote_reference(*, pull_request_number: int) -> str:
        """
        :return: The reference GitHub keeps the head under.
        """
        return f"refs/pull/{pull_request_number}/head"


@dataclass(frozen=True, kw_only=True)
class ConflictingHead:
    """
    A pull request left out of a batch, as git cannot merge it onto what is before it.
    """

    head: PullRequestHead
    """
    The head left out.
    """

    conflicted_paths: tuple[PurePosixPath, ...]
    """
    The files it conflicts in, in path order.
    """


@dataclass(frozen=True, kw_only=True)
class BatchMember:
    """
    A pull request of a batch, merged onto those before it.
    """

    head: PullRequestHead
    """
    The head merged.
    """

    merge: MergeCommit
    """
    The base with every pull request up to and including this one.
    """


@dataclass(frozen=True, kw_only=True)
class MergedBatch:
    """
    A base commit with pull requests merged onto it one after another.
    """

    base: GitCommit
    """
    The commit merged onto.
    """

    members: tuple[BatchMember, ...]
    """
    The pull requests merged, in order.
    """

    conflicting: tuple[ConflictingHead, ...]
    """
    The pull requests left out.
    """

    def commit_after(self, *, member_count: int) -> GitCommit:
        """
        :return: The base with only the first *member_count* pull requests.
        """
        if member_count == 0:
            return self.base
        return self.members[member_count - 1].merge

    @property
    def result(self) -> GitCommit:
        """
        The base with every pull request of the batch.
        """
        return self.commit_after(member_count=len(self.members))


# %% merging


@dataclass(frozen=True, kw_only=True)
class BatchMerger:
    """
    Reads pull requests from a repository and merges them.
    """

    remote: Remote
    """
    The repository the pull requests are open in, which is only read from.
    """

    base_branch_name: str
    """
    The branch they are landed on.
    """

    def fetch_base(self) -> GitCommit:
        """
        :return: The commit the base branch is at now.
        """
        return self.fetch(
            reference=f"refs/heads/{self.base_branch_name}",
            kept_as=LandingReference.BASE,
        )

    def fetch_head(self, *, pull_request_number: int) -> PullRequestHead:
        """
        :return: The commit the pull request is at now.
        """
        commit = self.fetch(
            reference=PullRequestHead.remote_reference(
                pull_request_number=pull_request_number
            ),
            kept_as=f"{LandingReference.HEADS}/{pull_request_number}",
        )
        return PullRequestHead(
            pull_request_number=pull_request_number, object_hash=commit.object_hash
        )

    def fetch(self, *, reference: str, kept_as: str) -> GitCommit:
        """
        :param reference: A reference of the remote.
        :param kept_as: The reference of this clone put where it is.
        :return: The commit it is at.
        :raises GitCommandFailed: If the remote has no such reference.
        """
        self.remote.git.run(
            "fetch",
            GitOption.QUIET,
            GitOption.NO_WRITE_FETCH_HEAD,
            self.remote.location,
            f"+{reference}:{kept_as}",
        )
        return GitCommit(object_hash=self.remote.git.commit_at(reference=kept_as))

    def merge(
        self, *, base: GitCommit, heads: Iterable[PullRequestHead]
    ) -> MergedBatch:
        """
        :return: The heads merged onto *base* in the order given, without those that
            conflict with what was merged before them.
        """
        members: list[BatchMember] = []
        conflicting: list[ConflictingHead] = []
        merged: GitCommit = base
        for head in heads:
            merge = self.remote.git.merge_commit(
                first=merged,
                second=head,
                message=f"Merge pull request #{head.pull_request_number}",
            )
            if merge.conflicted_paths:
                conflicting.append(
                    ConflictingHead(
                        head=head,
                        conflicted_paths=tuple(sorted(merge.conflicted_paths)),
                    )
                )
                continue
            members.append(BatchMember(head=head, merge=merge))
            merged = merge
        return MergedBatch(
            base=base, members=tuple(members), conflicting=tuple(conflicting)
        )
