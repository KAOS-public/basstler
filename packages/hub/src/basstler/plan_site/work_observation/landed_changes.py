"""
The pull requests merged into one repository, whose work each is, and what it took as
far as its commits show it.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cached_property
from typing import Self

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner, GitOutputMarker
from basstler.github.account import GitHubAccount
from basstler.github.repository import HasRepository
from basstler.plan_site.work_observation.commit_history import (
    CommitHistory,
    ListedCommit,
)
from basstler.recommender.owner_identity import OwnerIdentity
from basstler.recommender.work_past import LandedChange, WorkGroup, WorkGrouping
from basstler.regular_expression import (
    Anchor,
    CharacterRange,
    CharacterSet,
    CharacterClass,
    RegularExpression,
)

# %% the merge of a pull request


class MergeSubjectGroup(StrEnum):
    """
    The named parts of the subject of a commit merging a pull request.
    """

    NUMBER = "number"
    OWNER = "owner"
    BRANCH = "branch"


PULL_REQUEST_MERGE_SUBJECT = RegularExpression.sequence(
    Anchor.TEXT_START,
    "Merge ",
    RegularExpression.literal(text="pull request ").optional(),
    "#",
    CharacterRange.ASCII_DIGIT.one_or_more().captured_as(
        group=MergeSubjectGroup.NUMBER
    ),
    RegularExpression.sequence(
        " from ",
        CharacterSet.any_except("/")
        .one_or_more()
        .captured_as(group=MergeSubjectGroup.OWNER),
        "/",
        CharacterClass.NON_WHITESPACE.one_or_more().captured_as(
            group=MergeSubjectGroup.BRANCH
        ),
    ).optional(),
).compiled()
"""
What GitHub writes on a merge, such as ``Merge pull request #12 from someone/fix``, and
the shorter ``Merge #12`` of a pull request landed together with others.
"""


@dataclass(frozen=True, kw_only=True)
class PullRequestMerge:
    """
    Which pull request a commit merged.
    """

    pull_request_number: int
    """
    Its number.
    """

    owner_name: str | None
    """
    The owner of its branch's repository, ``None`` when the commit does not say.
    """

    branch_name: str | None
    """
    Its branch, ``None`` when the commit does not say.
    """

    @classmethod
    def named_in(cls, *, subject: str) -> Self | None:
        """
        :param subject: A commit's subject.
        :return: The pull request it says it merged, ``None`` when it says none.
        """
        found = PULL_REQUEST_MERGE_SUBJECT.match(subject)
        if found is None:
            return None
        return cls(
            pull_request_number=int(found[MergeSubjectGroup.NUMBER]),
            owner_name=found[MergeSubjectGroup.OWNER],
            branch_name=found[MergeSubjectGroup.BRANCH],
        )


# %% what counts as written


class WrittenFile(StrEnum):
    """
    The files a person or an assistant writes, as the paths git compares.
    """

    PYTHON = "*.py"
    MARKDOWN = "*.md"
    RESTRUCTURED_TEXT = "*.rst"
    LATEX = "*.tex"
    BIBLIOGRAPHY = "*.bib"
    PLAIN_TEXT = "*.txt"
    SHELL = "*.sh"
    POWERSHELL = "*.ps1"
    CPP = "*.cpp"
    WEB_PAGE = "*.html"
    STYLE_SHEET = "*.css"
    JAVASCRIPT = "*.js"
    TEMPLATE = "*.jinja"
    GRAPHQL = "*.graphql"
    YAML = "*.yaml"
    SHORT_YAML = "*.yml"
    TOML = "*.toml"
    SERVICE = "*.service"


class UnwrittenFile(StrEnum):
    """
    The files among them that a program wrote or that only record data.
    """

    AGENT_RULES = ":(exclude)AGENTS.md"
    DATABASE_INTERFACE = ":(exclude)*ormatic_interface*.py"
    TEST_DATA = ":(exclude)*/dataset/*"
    RECORDING = ":(exclude)*/recorded/*"


FILE_HEADER = "diff "
"""
Opens the part of a unified diff about one file, before its hunks.
"""

# %% the changes


@dataclass(frozen=True, kw_only=True)
class LandedChangeReading(HasRepository):
    """
    Reads the merged pull requests of one repository.
    """

    git: GitCommandRunner
    """
    The repository.
    """

    history: CommitHistory
    """
    Its commits.
    """

    grouping: WorkGrouping
    """
    What tells the owner's tools from the rest.
    """

    branch_owner_names: frozenset[str] | None
    """
    The owners of the repositories the owner's branches come from, in lower case;
    ``None`` when any branch may be theirs.
    """

    owner: OwnerIdentity
    """
    Which commits are the owner's.
    """

    opener_by_number: Mapping[int, GitHubAccount] = field(default_factory=dict)
    """
    Who opened each pull request that could be listed, by its number.
    """

    def changes(self) -> tuple[LandedChange, ...]:
        """
        :raises GitCommandFailed: If a merge cannot be read.
        :return: Each pull request merged from a branch that may be the owner's, once,
            without those that only gather others.
        """
        by_branch_name = sorted(
            self._every_landing(), key=lambda change: change.branch_name or ""
        )
        # Merged again with other work, the same commits come in twice; the merge that
        # names the branch is kept.
        return tuple({change.identity: change for change in by_branch_name}.values())

    def _every_landing(self) -> Iterator[LandedChange]:
        """
        :return: What each merge of a branch that may be the owner's brought.
        """
        for object_hash, merge in self._merge_by_hash.items():
            if not self._may_be_own(merge=merge):
                continue
            commit = self.history.commit_by_hash[object_hash]
            brought = self._commits_brought_by(commit=commit)
            written = [change for change in brought if not change.is_merge]
            is_gathering = any(
                change.object_hash in self._merge_by_hash for change in brought
            )
            if written and not is_gathering:
                yield self._change(commit=commit, merge=merge, written=written)

    @cached_property
    def _merge_by_hash(self) -> dict[str, PullRequestMerge]:
        """
        The merges of pull requests the default branch holds, by object hash.
        """
        reachable = self.git.run("rev-list", self.history.default_tip).splitlines()
        return {
            object_hash: merge
            for object_hash in reachable
            if (commit := self.history.commit_by_hash[object_hash]).is_merge
            and (merge := PullRequestMerge.named_in(subject=commit.change.subject))
        }

    def _may_be_own(self, *, merge: PullRequestMerge) -> bool:
        """
        :param merge: A merged pull request.
        :return: Whether its branch may be the owner's.
        """
        if self.branch_owner_names is None:
            return True
        return (merge.owner_name or "").casefold() in self.branch_owner_names

    def _commits_brought_by(self, *, commit: ListedCommit) -> list[ListedCommit]:
        """
        :param commit: A merge.
        :return: The commits its first parent did not hold.
        """
        first_parent = commit.parent_hashes[0]
        listing = self.git.run("rev-list", f"{first_parent}..{commit.object_hash}")
        return [
            self.history.commit_by_hash[object_hash]
            for object_hash in listing.splitlines()
            if object_hash != commit.object_hash
        ]

    def _change(
        self,
        *,
        commit: ListedCommit,
        merge: PullRequestMerge,
        written: list[ListedCommit],
    ) -> LandedChange:
        """
        :param commit: The merge.
        :param merge: The pull request it merged.
        :param written: The commits it brought, but the merges among them.
        :return: What the pull request took.
        """
        moments = [change.change.authored_at for change in written]
        line_count = self._written_line_count(commit=commit)
        return LandedChange(
            repository=self.repository,
            pull_request_number=merge.pull_request_number,
            branch_name=merge.branch_name,
            began_at=min(moments),
            last_written_at=max(moments),
            landed_at=commit.committed_at,
            hand_written_line_count=line_count,
            commit_day_count=len({moment.date() for moment in moments}),
            is_merged_by_author=(
                self.owner.wrote(author=commit.author)
                or commit.change.author_name
                in {change.change.author_name for change in written}
            ),
            merge_credit=self.owner.credit_of(
                opener=self._opener_of(merge=merge),
                authors=(change.author for change in written),
            ),
            group=self._group_of(commit=commit, line_count=line_count),
        )

    def _opener_of(self, *, merge: PullRequestMerge) -> GitHubAccount | None:
        """
        :param merge: A merged pull request.
        :return: Who opened it, the owner of its branch where it could not be listed,
            ``None`` when the merge names nobody either.
        """
        listed = self.opener_by_number.get(merge.pull_request_number)
        if listed is not None or merge.owner_name is None:
            return listed
        return GitHubAccount(login=merge.owner_name)

    def _group_of(self, *, commit: ListedCommit, line_count: int) -> WorkGroup:
        """
        :param commit: A merge.
        :param line_count: The lines written for it.
        :return: What most of them are for.
        """
        group = self.grouping.group_of_repository(repository=self.repository)
        if group is not None:
            return group
        patterns = self.grouping.tool_path_patterns
        if not patterns:
            return WorkGroup.RESEARCH
        other_line_count = self._written_line_count(
            commit=commit,
            left_out=tuple(f":(exclude,glob){pattern}" for pattern in patterns),
        )
        is_for_tools = 2 * other_line_count < line_count
        return WorkGroup.TOOLS if is_for_tools else WorkGroup.RESEARCH

    def _written_line_count(
        self, *, commit: ListedCommit, left_out: tuple[str, ...] = ()
    ) -> int:
        """
        :param commit: A merge.
        :param left_out: Paths left out besides :class:`UnwrittenFile`, as git takes
            them.
        :return: The lines it adds and removes, but empty ones and those that only moved
            to another place.
        """
        difference = self.git.run(
            "diff",
            GitOption.FIND_RENAMES,
            GitOption.NO_CONTEXT,
            GitOption.NO_COLOR,
            GitOption.NO_EXTERNAL_DIFF,
            commit.parent_hashes[0],
            commit.object_hash,
            GitOption.END_OF_OPTIONS,
            *WrittenFile,
            *UnwrittenFile,
            *left_out,
        )
        lines_by_sign: dict[str, Counter[str]] = {"+": Counter(), "-": Counter()}
        is_in_hunk = False
        for line in difference.split("\n"):
            sign, text = line[:1], line[1:].strip()
            if line.startswith(GitOutputMarker.HUNK_HEADER):
                is_in_hunk = True
            elif line.startswith(FILE_HEADER):
                is_in_hunk = False
            elif is_in_hunk and sign in lines_by_sign and text:
                lines_by_sign[sign][text] += 1
        added, removed = lines_by_sign.values()
        moved = added & removed
        return added.total() + removed.total() - 2 * moved.total()
