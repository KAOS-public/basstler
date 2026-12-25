"""
The commits of every branch of one repository, and which of them are a branch's own.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from functools import cached_property
from typing import Self

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit

# %% one commit


class CommitListingMark(StrEnum):
    """
    The control characters a listing of commits is written with, which no text of a
    commit holds and which are no white space, so that stripping a listing keeps them.
    """

    COMMIT_START = "\x01"
    FIELD_END = "\x02"


class CommitField(StrEnum):
    """
    What ``git log`` prints of a commit, in its own notation.
    """

    OBJECT_HASH = "%H"
    PARENTS = "%P"
    AUTHOR_NAME = "%an"
    AUTHOR_EMAIL = "%ae"
    AUTHOR_DATE = "%aI"
    COMMITTER_DATE = "%cI"
    SUBJECT = "%s"
    BODY = "%b"

    @staticmethod
    def format_option(*fields: CommitField) -> str:
        """
        :param fields: What to print of each commit, in order.
        :return: The option of ``git log`` printing them, each ended by
            :attr:`CommitListingMark.FIELD_END`.
        """
        ended = "".join(f"{field}{CommitListingMark.FIELD_END}" for field in fields)
        return GitOption.FORMAT.join_value(
            value=f"{CommitListingMark.COMMIT_START}{ended}"
        )

    @staticmethod
    def split_listing(*, listing: str) -> Iterator[list[str]]:
        """
        :param listing: What ``git log`` printed under :meth:`format_option`.
        :return: The fields of each commit, then whatever git printed after them.
        """
        for entry in listing.split(CommitListingMark.COMMIT_START)[1:]:
            yield entry.split(CommitListingMark.FIELD_END)


@dataclass(frozen=True, kw_only=True)
class ChangeIdentity:
    """
    What a commit keeps when it is rebased or carried to another branch.
    """

    author_name: str
    """
    Who wrote it.
    """

    authored_at: datetime
    """
    When it was written, to the second.
    """

    subject: str
    """
    The first line of its message.
    """


@dataclass(frozen=True, kw_only=True)
class ListedCommit(GitCommit):
    """
    One commit with what its repository says of it.
    """

    parent_hashes: tuple[str, ...]
    """
    The object hashes of its parents, the first one leading.
    """

    change: ChangeIdentity
    """
    What it is, wherever it was carried.
    """

    author_email: str
    """
    The address of whoever wrote it.
    """

    committed_at: datetime
    """
    When it came to where it is.
    """

    body: str
    """
    Its message below the subject.
    """

    @property
    def is_merge(self) -> bool:
        """
        Whether it only joins other commits.
        """
        return len(self.parent_hashes) > 1

    @property
    def is_by_bot(self) -> bool:
        """
        Whether a GitHub app wrote it, whose names all end the same way.
        """
        return self.change.author_name.endswith("[bot]")

    @property
    def landed_title(self) -> str:
        """
        The title of the pull request it merged: a merge commit has it below the
        subject, a squashed one before its number.
        """
        if self.is_merge:
            return self.body.partition("\n")[0]
        return self.change.subject.rpartition(" (#")[0] or self.change.subject


# %% every branch


@dataclass(frozen=True, kw_only=True)
class CommitHistory:
    """
    The commits of every branch of one repository.
    """

    commit_by_hash: dict[str, ListedCommit]
    """
    Each commit by its object hash.
    """

    tip_by_branch_name: dict[str, str]
    """
    The object hash each branch is at.
    """

    default_tip: str
    """
    The object hash the default branch is at.
    """

    @classmethod
    def read_from(cls, *, git: GitCommandRunner, default_reference: str) -> Self:
        """
        :param git: The repository.
        :param default_reference: The reference of its default branch.
        :raises GitCommandFailed: If the repository cannot be read.
        :return: Its commits.
        """
        listing = git.run(
            "log",
            GitOption.EVERY_BRANCH,
            GitOption.NO_SHOW_SIGNATURE,
            CommitField.format_option(
                CommitField.OBJECT_HASH,
                CommitField.PARENTS,
                CommitField.AUTHOR_NAME,
                CommitField.AUTHOR_EMAIL,
                CommitField.AUTHOR_DATE,
                CommitField.COMMITTER_DATE,
                CommitField.SUBJECT,
                CommitField.BODY,
            ),
            default_reference,
        )
        commits = {
            object_hash: ListedCommit(
                object_hash=object_hash,
                parent_hashes=tuple(parents.split()),
                change=ChangeIdentity(
                    author_name=author_name,
                    authored_at=datetime.fromisoformat(authored_at),
                    subject=subject,
                ),
                author_email=author_email,
                committed_at=datetime.fromisoformat(committed_at),
                body=body,
            )
            for (
                object_hash,
                parents,
                author_name,
                author_email,
                authored_at,
                committed_at,
                subject,
                body,
                _,
            ) in CommitField.split_listing(listing=listing)
        }
        tips = git.run(
            "for-each-ref",
            GitOption.FORMAT.join_value(value="%(objectname) %(refname:lstrip=2)"),
            "refs/heads",
        )
        return cls(
            commit_by_hash=commits,
            tip_by_branch_name={
                name: object_hash
                for object_hash, _, name in (
                    line.partition(" ") for line in tips.splitlines()
                )
            },
            default_tip=git.commit_at(reference=default_reference),
        )

    # %% the default branch

    @cached_property
    def default_line(self) -> dict[str, ListedCommit]:
        """
        The commits the default branch itself went through, the latest first, by hash.
        """
        return {
            commit.object_hash: commit
            for commit in self.walk_first_parents(tip=self.default_tip)
        }

    @cached_property
    def landed_hash_by_change(self) -> dict[ChangeIdentity, str]:
        """
        Every change on the default branch but the merges, by what it is, with its
        commit there.
        """
        landed: dict[ChangeIdentity, str] = {}
        waiting = [self.default_tip]
        seen = set(waiting)
        while waiting:
            commit = self.commit_by_hash[waiting.pop()]
            if not commit.is_merge:
                landed[commit.change] = commit.object_hash
            unseen = [name for name in commit.parent_hashes if name not in seen]
            seen.update(unseen)
            waiting.extend(unseen)
        return landed

    def shares_start_with(self, *, other: CommitHistory) -> bool:
        """
        :param other: Another repository's commits.
        :return: Whether both default branches began with the same commit, as a fork's
            and its upstream's did.
        """
        return next(reversed(self.default_line)) == next(reversed(other.default_line))

    def walk_first_parents(self, *, tip: str) -> Iterator[ListedCommit]:
        """
        :param tip: A commit's object hash.
        :return: The commit, then its first parent, and so on.
        """
        commit = self.commit_by_hash[tip]
        while commit.parent_hashes:
            yield commit
            commit = self.commit_by_hash[commit.parent_hashes[0]]
        yield commit


# %% a branch's own commits


@dataclass(frozen=True, kw_only=True)
class BranchOwnership:
    """
    Which commits of a repository are the work of which branch.
    """

    history: CommitHistory
    """
    The repository's commits.
    """

    landing_line: frozenset[str]
    """
    The hashes of the commits the default branches work lands on went through, where a
    branch stops being one.
    """

    @cached_property
    def _hashes_by_branch_name(self) -> dict[str, tuple[str, ...]]:
        """
        What each branch went through since it left :attr:`landing_line`, the latest
        first, commits of the branch it is stacked on included.
        """
        hashes: dict[str, tuple[str, ...]] = {}
        for name, tip in self.history.tip_by_branch_name.items():
            walked = []
            for commit in self.history.walk_first_parents(tip=tip):
                if commit.object_hash in self.landing_line:
                    break
                walked.append(commit.object_hash)
            hashes[name] = tuple(walked)
        return hashes

    @cached_property
    def _shortest_length_by_hash(self) -> dict[str, int]:
        """
        How many commits the shortest branch holding each commit has.
        """
        shortest: dict[str, int] = {}
        for hashes in self._hashes_by_branch_name.values():
            for object_hash in hashes:
                shortest[object_hash] = min(
                    len(hashes), shortest.get(object_hash, len(hashes))
                )
        return shortest

    def commits_of(self, *, branch_name: str) -> tuple[ListedCommit, ...]:
        """
        :param branch_name: A branch.
        :return: The commits made on it, the latest first, without merges and without
            those of a branch it is stacked on; none for a branch that is gone.
        """
        hashes = self._hashes_by_branch_name.get(branch_name, ())
        own = (
            self.history.commit_by_hash[object_hash]
            for object_hash in hashes
            if self._shortest_length_by_hash[object_hash] == len(hashes)
        )
        return tuple(commit for commit in own if not commit.is_merge)

    def is_only_branch_at_tip(self, *, branch_name: str) -> bool:
        """
        :param branch_name: A branch.
        :return: Whether no other branch is at the same commit, whose work it may be.
        """
        tips = list(self.history.tip_by_branch_name.values())
        return tips.count(self.history.tip_by_branch_name[branch_name]) == 1
