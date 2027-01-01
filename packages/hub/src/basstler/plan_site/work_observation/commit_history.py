"""
The commits of every branch of one repository, and which of them are a branch's own.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from functools import cached_property
from typing import Self

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.github.account import APP_LOGIN_ENDING
from basstler.github.rest_models import CommitAuthor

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


REVERT_ANNOUNCEMENT = "This reverts commit "
"""
What git writes before the hash of the commit a revert takes back.
"""

REVERT_TITLE_START = 'Revert "'
"""
What git and GitHub write before the title of what a revert takes back.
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
    def author(self) -> CommitAuthor:
        """
        Whom git names as its author.
        """
        return CommitAuthor(name=self.change.author_name, email=self.author_email)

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
        return self.change.author_name.endswith(APP_LOGIN_ENDING)

    @property
    def reverted_hash(self) -> str | None:
        """
        The object hash of the commit its message says it reverts, ``None`` when it says
        of none.
        """
        _, _, named = self.body.partition(REVERT_ANNOUNCEMENT)
        return named[: len(self.object_hash)] or None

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

    def days_written(
        self, *, is_counted: Callable[[ListedCommit], bool]
    ) -> tuple[date, ...]:
        """
        :param is_counted: Whether a commit counts, a merge never does.
        :return: Each day one was written, by its author's clock, the earliest first.
        """
        return tuple(
            sorted(
                {
                    commit.change.authored_at.date()
                    for commit in self.commit_by_hash.values()
                    if not commit.is_merge and is_counted(commit)
                }
            )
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
        commit there, one that was not reverted before one that was.
        """
        return {
            commit.change: commit.object_hash
            for commit in sorted(
                self._landed_commits,
                key=lambda commit: commit.object_hash not in self.reverted_hashes,
            )
            if not commit.is_merge
        }

    def changes_reached_from(self, *, branch_name: str) -> frozenset[ChangeIdentity]:
        """
        :param branch_name: A branch.
        :return: What each commit before its tip is, none for a branch that is gone.
        """
        tip = self.tip_by_branch_name.get(branch_name)
        if tip is None:
            return frozenset()
        return frozenset(
            self.commit_by_hash[object_hash].change
            for object_hash in self._hashes_reached_from(
                tips=(tip,), without=frozenset()
            )
        )

    @cached_property
    def _landed_hashes(self) -> frozenset[str]:
        """
        The object hash of every commit on the default branch.
        """
        return self._hashes_reached_from(tips=(self.default_tip,), without=frozenset())

    def _hashes_reached_from(
        self, *, tips: tuple[str, ...], without: frozenset[str]
    ) -> frozenset[str]:
        """
        :param tips: Object hashes of commits.
        :param without: Object hashes to stop before.
        :return: The commits and everything before them.
        """
        reached: set[str] = set()
        waiting = list(tips)
        while waiting:
            name = waiting.pop()
            if name in reached or name in without:
                continue
            reached.add(name)
            waiting.extend(self.commit_by_hash[name].parent_hashes)
        return frozenset(reached)

    @cached_property
    def reverted_hashes(self) -> frozenset[str]:
        """
        The commits of the default branch a later one took back, unless that one was
        taken back itself; a merge stands for the commits it brought.
        """
        reverted: set[str] = set()
        for commit in self._landed_commits:
            if commit.object_hash in reverted:
                continue
            target = commit.reverted_hash or self._hash_reverted_by_title(commit=commit)
            if target in self._landed_hashes:
                reverted |= self._hashes_brought_by(object_hash=target)
        return frozenset(reverted)

    @cached_property
    def _landed_commits(self) -> tuple[ListedCommit, ...]:
        """
        Every commit on the default branch, the latest first.
        """
        return tuple(
            commit
            for commit in self.commit_by_hash.values()
            if commit.object_hash in self._landed_hashes
        )

    def _hash_reverted_by_title(self, *, commit: ListedCommit) -> str | None:
        """
        :param commit: A commit of the default branch naming no hash it reverts.
        :return: The latest commit before it with the title it says it reverts, ``None``
            when it says of none.
        """
        title = commit.landed_title
        if not title.startswith(REVERT_TITLE_START):
            return None
        reverted_title = title.removeprefix(REVERT_TITLE_START).removesuffix('"')
        position = self._landed_commits.index(commit)
        return next(
            (
                earlier.object_hash
                for earlier in self._landed_commits[position + 1 :]
                if reverted_title in (earlier.change.subject, earlier.landed_title)
            ),
            None,
        )

    def _hashes_brought_by(self, *, object_hash: str) -> frozenset[str]:
        """
        :param object_hash: A commit.
        :return: The commit, and for a merge every commit it joined to its first parent.
        """
        first_parent, joined = (
            self.commit_by_hash[object_hash].parent_hashes[:1],
            self.commit_by_hash[object_hash].parent_hashes[1:],
        )
        if not joined:
            return frozenset({object_hash})
        before = self._hashes_reached_from(tips=first_parent, without=frozenset())
        return self._hashes_reached_from(tips=joined, without=before) | {object_hash}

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
