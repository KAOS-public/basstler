"""
What a repository's default branch holds, and the changes that landed on it.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import IntEnum, StrEnum
from functools import cached_property
from pathlib import PurePosixPath

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner, GitOutputMarker
from basstler.git.remote import Remote
from basstler.git.remote_branch import RemoteBranch
from basstler.git.commit import GitCommit
from basstler.github.repository import HasRepository
from basstler.plan.plan_check.finding import Evidence, FailedRead, NotChecked
from basstler.regular_expression import (
    Anchor,
    CharacterClass,
    CharacterRange,
    CharacterSet,
    PatternPiece,
    RegularExpression,
    Separator,
    Wildcard,
)

# %% one landed change


class MergeMessageGroup(StrEnum):
    """
    What GitHub's message of a merge says of the pull request it merges.
    """

    NUMBER = "number"
    """
    The pull request's number.
    """

    BRANCH_NAME = "branch_name"
    """
    The merged branch.
    """

    TITLE = "title"
    """
    The pull request's title.
    """


@dataclass(frozen=True, kw_only=True)
class LandedChange:
    """
    One change on the default branch: a merged pull request, or a commit made there.
    """

    commit: GitCommit
    """
    The commit that brought the change onto the branch.
    """

    landed_at: datetime
    """
    When it did.
    """

    is_merge: bool
    """
    Whether that commit merges others.
    """

    message: str
    """
    That commit's message.
    """

    @staticmethod
    def merge_message_pattern() -> re.Pattern[str]:
        """
        :return: The pattern of the message GitHub gives the merge of a pull request.
        """
        return (
            RegularExpression.sequence(
                Anchor.TEXT_START,
                "Merge pull request #",
                CharacterClass.DIGIT.one_or_more().captured_as(
                    group=MergeMessageGroup.NUMBER
                ),
                " from ",
                CharacterClass.NON_WHITESPACE.one_or_more(shortest=True),
                "/",
                CharacterClass.NON_WHITESPACE.one_or_more().captured_as(
                    group=MergeMessageGroup.BRANCH_NAME
                ),
                Separator.LINE_BREAK.one_or_more(),
                Wildcard.ANY_CHARACTER_EXCEPT_LINE_BREAK.one_or_more().captured_as(
                    group=MergeMessageGroup.TITLE
                ),
            )
        ).compiled()

    @staticmethod
    def squash_title_pattern() -> re.Pattern[str]:
        """
        :return: The pattern of the end of the first line GitHub gives a pull request
            it squashes into one commit.
        """
        return RegularExpression.sequence(
            " (#",
            CharacterClass.DIGIT.one_or_more().captured_as(
                group=MergeMessageGroup.NUMBER
            ),
            ")",
            Anchor.LINE_END,
        ).compiled()

    @property
    def pull_request_number(self) -> int | None:
        """
        The number of the pull request it is, ``None`` for a commit made on the branch.
        """
        message = self.merged_pull_request or self.squash_title_pattern().search(
            self.first_line
        )
        return None if message is None else int(message[MergeMessageGroup.NUMBER])

    @cached_property
    def merged_pull_request(self) -> re.Match[str] | None:
        """
        What the message says of the merged pull request, ``None`` for another change.
        """
        return self.merge_message_pattern().match(self.message)

    @property
    def title(self) -> str:
        """
        The merged pull request's title, or the first line of another change's message.
        """
        if self.merged_pull_request is None:
            return self.squash_title_pattern().sub("", self.first_line)
        return self.merged_pull_request[MergeMessageGroup.TITLE]

    @property
    def first_line(self) -> str:
        """
        The first line of its message.
        """
        return self.message.partition("\n")[0]

    @property
    def branch_name(self) -> str | None:
        """
        The merged pull request's branch, ``None`` for another change.
        """
        if self.merged_pull_request is None:
            return None
        return self.merged_pull_request[MergeMessageGroup.BRANCH_NAME]


# %% the branch


class RevertMessageGroup(StrEnum):
    """
    What git's message of a revert names.
    """

    COMMIT = "commit"
    """
    The hash of the commit taken back.
    """

    NUMBER = "number"
    """
    The number of the pull request taken back.
    """


class GitSearchStatus(IntEnum):
    """
    The exit status ``git grep`` ends with where it did search.
    """

    FOUND = 0
    """
    Something matches.
    """

    NOTHING_FOUND = 1
    """
    Nothing does.
    """


@dataclass(frozen=True, kw_only=True)
class NameSearch:
    """
    Which names a commit holds.
    """

    found: frozenset[str]
    """
    Those found.
    """

    failure: FailedRead | None = None
    """
    Why the others may be there all the same, ``None`` where all were looked for.
    """


@dataclass(frozen=True, kw_only=True)
class BranchDefinitions:
    """
    Which names of code an item's own branch defines.
    """

    added: frozenset[str] = frozenset()
    """
    Those it defines anew since it left the default branch.
    """

    kept: frozenset[str] = frozenset()
    """
    Those it still has from there.
    """

    failure: NotChecked | None = None
    """
    Why neither is known, ``None`` where the branch was read.
    """

    is_absent: bool = False
    """
    Whether that is because the repository has no such branch.
    """


class DefinitionKeyword(StrEnum):
    """
    The words a class or function is defined with.
    """

    CLASS = "class"
    """
    A class.
    """

    PYTHON_FUNCTION = "def"
    """
    A Python function.
    """

    SCRIPT_FUNCTION = "function"
    """
    A JavaScript or shell function.
    """


class DefinitionGroup(StrEnum):
    """
    The group of a pattern that holds what a line defines.
    """

    NAME = "name"
    """
    The class's or function's name.
    """


@dataclass(frozen=True, kw_only=True)
class DefaultBranch(HasRepository):
    """
    A repository's default branch at one commit.
    """

    git: GitCommandRunner
    """
    The clone holding the commit.
    """

    commit: GitCommit
    """
    The commit the branch is read at.
    """

    remote_name: str = "origin"
    """
    The clone's name of the repository.
    """

    @cached_property
    def changes(self) -> tuple[LandedChange, ...]:
        """
        Every change that landed on the branch, oldest first.
        """
        log = self.git.run(
            "log",
            GitOption.FIRST_PARENT,
            GitOption.REVERSE,
            GitOption.NUL_TERMINATED,
            GitOption.FORMAT.join_value(value="%H%x00%ct%x00%P%x00%B"),
            self.commit.object_hash,
        )
        return tuple(
            LandedChange(
                commit=GitCommit(object_hash=object_hash),
                landed_at=datetime.fromtimestamp(int(seconds), tz=UTC),
                is_merge=" " in parents,
                message=message,
            )
            for object_hash, seconds, parents, message in itertools.batched(
                log.removesuffix(GitOutputMarker.PATH_TERMINATOR).split(
                    GitOutputMarker.PATH_TERMINATOR
                ),
                4,
                strict=True,
            )
        )

    @cached_property
    def revert_pattern(self) -> re.Pattern[str]:
        """
        The pattern of what git writes in the message of a revert, or GitHub in the
        description of a pull request that reverts one of the repository.
        """
        return RegularExpression.either(
            RegularExpression.sequence(
                "This reverts commit ",
                CharacterSet.any_of(CharacterRange.ASCII_DIGIT, "abcdef")
                .repeated(minimum=7, maximum=40)
                .captured_as(group=RevertMessageGroup.COMMIT),
            ),
            RegularExpression.sequence(
                f"Reverts {self.repository.full_name}#",
                CharacterClass.DIGIT.one_or_more().captured_as(
                    group=RevertMessageGroup.NUMBER
                ),
            ),
        ).compiled()

    def commits_reverted_by(self, *, message: str) -> Iterator[str]:
        """
        :param message: A commit's message.
        :return: The hash of each commit it says it takes back.
        """
        for match in self.revert_pattern.finditer(message):
            if match[RevertMessageGroup.COMMIT] is not None:
                yield match[RevertMessageGroup.COMMIT]
                continue
            number = int(match[RevertMessageGroup.NUMBER])
            yield from (
                change.commit.object_hash
                for change in self.changes
                if change.pull_request_number == number
            )

    @cached_property
    def reverted_commits(self) -> frozenset[str]:
        """
        The hash of each commit taken back and not brought back since.
        """
        log = self.git.run(
            "log",
            GitOption.NUL_TERMINATED,
            GitOption.FORMAT.join_value(value="%H%x00%B"),
            self.commit.object_hash,
        )
        reverted: set[str] = set()
        for object_hash, message in itertools.batched(
            log.removesuffix(GitOutputMarker.PATH_TERMINATOR).split(
                GitOutputMarker.PATH_TERMINATOR
            ),
            2,
            strict=True,
        ):
            if object_hash not in reverted:
                reverted.update(self.commits_reverted_by(message=message))
        return frozenset(reverted)

    @cached_property
    def standing_changes(self) -> tuple[LandedChange, ...]:
        """
        Those of :attr:`changes` that were not reverted.
        """
        return tuple(
            change
            for change in self.changes
            if change.commit.object_hash not in self.reverted_commits
        )

    def reverted_pull_request(self, *, number: int) -> bool:
        """
        :param number: A merged pull request's number.
        :return: Whether what it brought was taken back.
        """
        return any(
            change.pull_request_number == number
            and change.commit.object_hash in self.reverted_commits
            for change in self.changes
        )

    @cached_property
    def merges_by_branch(self) -> dict[str, LandedChange]:
        """
        The latest standing merge of each branch.
        """
        return {
            change.branch_name: change
            for change in self.standing_changes
            if change.branch_name is not None
        }

    def changes_since(self, *, moment: datetime) -> tuple[LandedChange, ...]:
        """
        :param moment: When to start.
        :return: The changes that landed after it, oldest first.
        """
        return tuple(change for change in self.changes if change.landed_at > moment)

    def commit_at(self, *, moment: datetime) -> GitCommit | None:
        """
        :param moment: A moment in the branch's life.
        :return: The commit the branch was at then, ``None`` before its first.
        """
        return next(
            (
                change.commit
                for change in reversed(self.changes)
                if change.landed_at <= moment
            ),
            None,
        )

    def evidence_of(self, *, change: LandedChange) -> Evidence:
        """
        :param change: One of :attr:`changes`.
        :return: Where it can be read.
        """
        return Evidence(
            quote=f"{change.title}, landed {change.landed_at.date().isoformat()}",
            address=self.repository.commit_url(commit=change.commit),
        )

    def messages_of(self, *, change: LandedChange) -> str:
        """
        :param change: One of :attr:`changes`.
        :return: The messages of the commits it brought.
        """
        if not change.is_merge:
            return change.message
        merge = change.commit.object_hash
        return self.git.run(
            "log",
            GitOption.NO_MERGES,
            GitOption.FORMAT.join_value(value="%B"),
            f"{merge}^1..{merge}^2",
        )

    def holds(self, *, commit: str) -> bool:
        """
        :param commit: A commit's hash, abbreviated or not.
        :return: Whether it is one of the branch's.
        """
        return self.git.contains(candidate=commit, descendant=self.commit.object_hash)

    def names_at(self, *, commit: GitCommit, names: Collection[str]) -> NameSearch:
        """
        :param commit: One of the branch's commits.
        :param names: Names of files, modules and code.
        :return: Those the commit holds: as a file or directory of that name, as a file
            made from others, which it ignores, or, where the name has no suffix, as a
            word in a file.
        """
        ignored = self.git.file_at(
            commit=commit.object_hash, path=PurePosixPath(".gitignore")
        )
        made = frozenset(names) & {
            PurePosixPath(pattern).name for pattern in (ignored or "").splitlines()
        }
        search = self._search(commit=commit, names=set(names) - made, words_before=())
        return replace(search, found=search.found | made)

    def definitions_at(
        self, *, commit: GitCommit, names: Collection[str]
    ) -> NameSearch:
        """
        :param commit: A commit.
        :param names: Names of files, modules and code.
        :return: Those the commit defines: as a file or directory, a class or a
            function. A name only mentioned, as a tool's in a document, is not.
        """
        return self._search(
            commit=commit,
            names=names,
            words_before=(
                RegularExpression.either(*DefinitionKeyword),
                Separator.SPACE,
            ),
        )

    def definitions_of_branch(
        self, *, branch_name: str, names: Collection[str]
    ) -> BranchDefinitions:
        """
        :param branch_name: Another branch of the repository, read as it is there now.
        :param names: Names of files, modules and code.
        :return: Those the branch defines. A name this one lost since the branch left
            it is still held there, but not added.
        """
        # Fetched by the remote's name, git would move the person's own references too.
        address = Remote(git=self.git, location=self.remote_name).url
        branch = RemoteBranch(
            repository=Remote(git=self.git, location=address), name=branch_name
        )
        listing = branch.listing_attempt()
        if listing.succeeded and not listing.output:
            return replace(
                self.unread_branch(name=branch_name, reason="there is none"),
                is_absent=True,
            )
        fetched = branch.fetch_attempt()
        if not fetched.succeeded:
            return self.unread_branch(name=branch_name, reason=fetched.error_output)
        changes = self.git.attempt(
            "diff",
            GitOption.NO_CONTEXT,
            GitOption.NO_COLOR,
            GitOption.NO_EXTERNAL_DIFF,
            f"{self.commit.object_hash}...{branch.local_reference}",
        )
        if not changes.succeeded:
            return self.unread_branch(name=branch_name, reason=changes.error_output)
        held = self.definitions_at(
            commit=GitCommit(
                object_hash=self.git.commit_at(reference=branch.local_reference)
            ),
            names=names,
        )
        if held.failure is not None:
            return self.unread_branch(name=branch_name, reason=held.failure.reason)
        added = [
            line.removeprefix("+")
            for line in changes.output.split("\n")
            if line.startswith("+")
        ]
        words = CharacterClass.WORD_CHARACTER.one_or_more()
        definition = RegularExpression.sequence(
            Anchor.WORD_BOUNDARY,
            RegularExpression.either(*DefinitionKeyword),
            Separator.SPACE,
            words.captured_as(group=DefinitionGroup.NAME),
        ).compiled()
        defined = {name for line in added for name in definition.findall(line)}
        # Of a file it adds or changes, a diff's header gives the path.
        files = self.names_of_paths(
            paths=(
                PurePosixPath(line.removeprefix("++ b/"))
                for line in added
                if line.startswith("++ b/")
            )
        )
        added_names = frozenset(names) & (defined | files)
        return BranchDefinitions(added=added_names, kept=held.found - added_names)

    @staticmethod
    def unread_branch(*, name: str, reason: str) -> BranchDefinitions:
        """
        :param name: A branch's name.
        :param reason: Why it was not read.
        :return: That nothing is known of what it defines.
        """
        return BranchDefinitions(
            failure=NotChecked(
                subject=f"branch {name}",
                reason=f"as git could not read it: {' '.join(reason.split())}",
            )
        )

    @staticmethod
    def names_of_paths(*, paths: Iterable[PurePosixPath]) -> frozenset[str]:
        """
        :param paths: Paths of files.
        :return: The names the files, their modules and their directories go by.
        """
        return frozenset(part for path in paths for part in (*path.parts, path.stem))

    def _search(
        self,
        *,
        commit: GitCommit,
        names: Collection[str],
        words_before: tuple[PatternPiece, ...],
    ) -> NameSearch:
        """
        :param commit: A commit.
        :param names: Names of files, modules and code.
        :param words_before: What has to stand before a word in a file.
        :return: Those the commit has a file or directory of, or holds as a word.
        """
        files = frozenset(names) & self.names_of_paths(
            paths=self.git.paths_at(commit=commit.object_hash)
        )
        # One pattern for all: git takes a hundred times longer over one for each.
        words = sorted(name for name in set(names) - files if name.isidentifier())
        if not words:
            return NameSearch(found=files)
        search = self.git.attempt(
            "grep",
            GitOption.NO_FILE_NAMES,
            GitOption.WITHOUT_BINARY_FILES,
            GitOption.ONLY_MATCHING,
            GitOption.PERL_COMPATIBLE_REGULAR_EXPRESSION,
            GitOption.PATTERN,
            str(
                RegularExpression.sequence(
                    Anchor.WORD_BOUNDARY,
                    *words_before,
                    RegularExpression.either(*words),
                    Anchor.WORD_BOUNDARY,
                )
            ),
            commit.object_hash,
        )
        if search.exit_status > GitSearchStatus.NOTHING_FOUND:
            return NameSearch(
                found=files,
                failure=FailedRead(
                    subject="names of code the plans mention",
                    reason=f"git could not search the files: {search.error_output}",
                ),
            )
        found = (line.split(" ")[-1] for line in search.output.splitlines())
        return NameSearch(found=files.union(found))
