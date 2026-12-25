"""
What a repository's default branch holds, and the changes that landed on it.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Collection
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from functools import cached_property

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner, GitOutputMarker
from basstler.git.commit import GitCommit
from basstler.github.repository import HasRepository
from basstler.plan.plan_check.finding import Evidence
from basstler.regular_expression import (
    Anchor,
    CharacterClass,
    RegularExpression,
    Separator,
    Wildcard,
)

# %% one landed change


class MergeMessageGroup(StrEnum):
    """
    What GitHub's message of a merge says of the pull request it merges.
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
                CharacterClass.DIGIT.one_or_more(),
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
            return self.message.partition("\n")[0]
        return self.merged_pull_request[MergeMessageGroup.TITLE]

    @property
    def branch_name(self) -> str | None:
        """
        The merged pull request's branch, ``None`` for another change.
        """
        if self.merged_pull_request is None:
            return None
        return self.merged_pull_request[MergeMessageGroup.BRANCH_NAME]


# %% the branch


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

    def names_at(self, *, commit: GitCommit, names: Collection[str]) -> frozenset[str]:
        """
        :param commit: One of the branch's commits.
        :param names: Names of files, modules and code.
        :return: Those the commit holds: as a file or directory of that name, or, where
            the name has no suffix, as a word in a file.
        """
        present = self.files_at(commit=commit, names=names)
        return present | self._words_at(commit=commit, words=set(names) - present)

    def definitions_at(
        self, *, commit: GitCommit, names: Collection[str]
    ) -> frozenset[str]:
        """
        :param commit: One of the branch's commits.
        :param names: Names of files, modules and code.
        :return: Those the commit defines: as a file or directory, a class or a
            function. A name only mentioned, as a tool's in a document, is not.
        """
        present = self.files_at(commit=commit, names=names)
        return present | self._words_at(
            commit=commit,
            words=set(names) - present,
            before=f"({'|'.join(DefinitionKeyword)}) ",
        )

    def files_at(self, *, commit: GitCommit, names: Collection[str]) -> frozenset[str]:
        """
        :param commit: One of the branch's commits.
        :param names: Names of files and modules.
        :return: Those that a file, with or without its suffix, or a directory has.
        """
        return frozenset(names) & {
            part
            for path in self.git.paths_at(commit=commit.object_hash)
            for part in (*path.parts, path.stem)
        }

    def _words_at(
        self, *, commit: GitCommit, words: Collection[str], before: str = ""
    ) -> frozenset[str]:
        """
        :param commit: One of the branch's commits.
        :param words: Names, of which only identifiers are looked for.
        :param before: What has to stand before one, as an extended regular expression.
        :return: Those found in the commit's files.
        """
        # One pattern for all: git takes a hundred times longer over one for each.
        alternatives = "|".join(sorted(word for word in words if word.isidentifier()))
        if not alternatives:
            return frozenset()
        found = self.git.attempt(
            "grep",
            GitOption.NO_FILE_NAMES,
            GitOption.WITHOUT_BINARY_FILES,
            GitOption.ONLY_MATCHING,
            GitOption.WHOLE_WORDS,
            GitOption.EXTENDED_REGULAR_EXPRESSION,
            GitOption.PATTERN,
            f"{before}({alternatives})",
            commit.object_hash,
        )
        return frozenset(line.split(" ")[-1] for line in found.output.splitlines())
