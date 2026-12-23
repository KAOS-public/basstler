"""
The open pull requests of a repository, and which of them builds on which.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from functools import cached_property
from typing import Annotated

from pydantic import Field

from basstler.git.command_options import GitOption
from basstler.git.commands import HasGitCommandRunner
from basstler.github.repository_access import CommitCheckReader
from basstler.github.rest_models import PullRequestEnd, RestPullRequestSummary
from basstler.open_pull_requests.change import CommitText, OwnChange

# %% what a description says


class RefusalToMerge(StrEnum):
    """
    The words a description says with that its pull request is not to be merged.
    """

    NEVER_MERGED = "never merged"
    """
    As in "Experiment sandbox, never merged".
    """

    NEVER_MERGES = "never merges"
    """
    As in "this branch never merges".
    """

    NOT_MEANT_TO_MERGE = "not meant to merge"
    """
    As in "Draft, not meant to merge itself".
    """

    NOT_TO_BE_MERGED = "not to be merged"
    """
    As in "this one is not to be merged".
    """

    NOT_FOR_MERGING = "not for merging"
    """
    As in "Not for merging directly".
    """

    DO_NOT_MERGE = "do not merge"
    """
    The usual instruction.
    """


# %% limits

LARGEST_OWN_SHARE_OF_A_COLLECTION = 1 / 3
"""
The largest share of a pull request's lines that may be its own while it still only
collects those of others.
"""

# %% one open pull request


class OpenPullRequest(RestPullRequestSummary):
    """
    An open pull request, as GitHub lists it.
    """

    created_at: datetime
    """
    When it was opened.
    """

    description: Annotated[str | None, Field(alias="body")]
    """
    Its description, ``None`` for an empty one.
    """

    @property
    def refusal_to_merge(self) -> str | None:
        """
        The line of the description, before its first heading, that says it is not to be
        merged, ``None`` when none does.
        """
        introduction, _, _ = f"\n{self.description or ''}".partition("\n#")
        return next(
            (
                line.strip()
                for line in introduction.splitlines()
                if any(words in line.casefold() for words in RefusalToMerge)
            ),
            None,
        )


# %% all of them


@dataclass(frozen=True, kw_only=True)
class OpenPile(HasGitCommandRunner):
    """
    Every open pull request of a repository at one moment, whose commits
    :attr:`git`'s clone holds.
    """

    pull_requests: tuple[OpenPullRequest, ...]
    """
    The open pull requests.
    """

    default_branch: PullRequestEnd
    """
    The branch everything lands on, at the commit it is at.
    """

    checks: CommitCheckReader = field(compare=False)
    """
    Where the checks of a commit are read.
    """

    @cached_property
    def by_branch_name(self) -> dict[str, OpenPullRequest]:
        """
        The open pull request opened from each branch.
        """
        return {
            pull_request.head.name: pull_request
            for pull_request in sorted(
                self.pull_requests, key=lambda one: one.number, reverse=True
            )
        }

    @cached_property
    def unlanded_commits(self) -> dict[int, frozenset[str]]:
        """
        The commits of each pull request's branch the default branch lacks, by the pull
        request's number.
        """
        return {
            pull_request.number: frozenset(
                self.git.run(
                    "rev-list",
                    pull_request.head.commit,
                    f"^{self.default_branch.commit}",
                ).splitlines()
            )
            for pull_request in self.pull_requests
        }

    # %% what builds on what

    def declared_parent_of(
        self, *, pull_request: OpenPullRequest
    ) -> OpenPullRequest | None:
        """
        :param pull_request: An open pull request.
        :return: The other open pull request whose branch it is opened on, if any.
        """
        if pull_request.base.name == self.default_branch.name:
            return None
        parent = self.by_branch_name.get(pull_request.base.name)
        return None if parent is pull_request else parent

    def declared_ancestors_of(
        self, *, pull_request: OpenPullRequest
    ) -> tuple[OpenPullRequest, ...]:
        """
        :param pull_request: An open pull request.
        :return: Every open pull request below it by their bases, the nearest first.
        """
        ancestors: list[OpenPullRequest] = []
        parent = self.declared_parent_of(pull_request=pull_request)
        while parent is not None and parent not in (pull_request, *ancestors):
            ancestors.append(parent)
            parent = self.declared_parent_of(pull_request=parent)
        return tuple(ancestors)

    def included_in(
        self, *, pull_request: OpenPullRequest
    ) -> tuple[OpenPullRequest, ...]:
        """
        :param pull_request: An open pull request.
        :return: The others whose every commit its branch holds, though they are not
            below it by their bases, held by one that is, nor stacked on it.
        """
        ancestors = self.declared_ancestors_of(pull_request=pull_request)
        commits = self.unlanded_commits[pull_request.number].difference(
            *(self.unlanded_commits[ancestor.number] for ancestor in ancestors)
        )
        return tuple(
            other
            for other in self.pull_requests
            if other is not pull_request
            and other not in ancestors
            and other.head.commit in commits
            and other.head.commit != pull_request.head.commit
            and pull_request not in self.declared_ancestors_of(pull_request=other)
        )

    @cached_property
    def undeclared_parents(self) -> dict[int, OpenPullRequest]:
        """
        By the number of each pull request on the default branch that adds to the
        commits of others, the last of those others' first chain.
        """
        parents = {}
        for pull_request in self.pull_requests:
            ends = self._ends_included_in(pull_request=pull_request)
            if (
                ends
                and pull_request.base.name == self.default_branch.name
                and not self._only_collects(pull_request=pull_request)
            ):
                parents[pull_request.number] = ends[0]
        return parents

    @cached_property
    def collections(self) -> dict[int, OpenPullRequest]:
        """
        By the number of each pull request, the one that is to land, holds all its
        commits and only collects others; the smallest when several do.
        """
        collections = {}
        for pull_request in sorted(
            self.pull_requests,
            key=lambda one: len(self.unlanded_commits[one.number]),
            reverse=True,
        ):
            if pull_request.refusal_to_merge is None and self._only_collects(
                pull_request=pull_request
            ):
                included = self.included_in(pull_request=pull_request)
                collections.update({other.number: pull_request for other in included})
        return collections

    def _only_collects(self, *, pull_request: OpenPullRequest) -> bool:
        """
        :param pull_request: An open pull request.
        :return: Whether it brings several chains together and adds little of its own.
        """
        if len(self._ends_included_in(pull_request=pull_request)) < 2:
            return False
        included = self.included_in(pull_request=pull_request)
        own_commits = self.git.run(
            "rev-list",
            GitOption.NO_MERGES,
            pull_request.head.commit,
            f"^{self.default_branch.commit}",
            *(f"^{other.head.commit}" for other in included),
        ).splitlines()
        own_line_count = sum(
            OwnChange(
                git=self.git, base_commit=f"{commit}^", head_commit=commit
            ).line_count
            for commit in own_commits
        )
        whole = self.own_change_of(pull_request=pull_request)
        return own_line_count <= LARGEST_OWN_SHARE_OF_A_COLLECTION * whole.line_count

    def _ends_included_in(
        self, *, pull_request: OpenPullRequest
    ) -> tuple[OpenPullRequest, ...]:
        """
        :param pull_request: An open pull request.
        :return: Those of :meth:`included_in` no other of them holds.
        """
        included = self.included_in(pull_request=pull_request)
        return tuple(
            one
            for one in included
            if not any(
                one.head.commit in self.unlanded_commits[other.number]
                and one.head.commit != other.head.commit
                for other in included
            )
        )

    def parent_of(self, *, pull_request: OpenPullRequest) -> OpenPullRequest | None:
        """
        :param pull_request: An open pull request.
        :return: The open pull request it builds on, if any.
        """
        return self.declared_parent_of(
            pull_request=pull_request
        ) or self.undeclared_parents.get(pull_request.number)

    def ancestors_of(
        self, *, pull_request: OpenPullRequest
    ) -> tuple[OpenPullRequest, ...]:
        """
        :param pull_request: An open pull request.
        :return: Every open pull request that has to land before it, the nearest first.
        """
        ancestors: list[OpenPullRequest] = []
        parent = self.parent_of(pull_request=pull_request)
        while parent is not None and parent not in (pull_request, *ancestors):
            ancestors.append(parent)
            parent = self.parent_of(pull_request=parent)
        return tuple(ancestors)

    def commits_of_abandoned_base(self, *, pull_request: OpenPullRequest) -> int:
        """
        :param pull_request: An open pull request.
        :return: How many commits the default branch lacks of the branch it is opened
            on, when no open pull request would bring them there.
        """
        if (
            pull_request.base.name == self.default_branch.name
            or self.parent_of(pull_request=pull_request) is not None
        ):
            return 0
        return int(
            self.git.run(
                "rev-list",
                GitOption.COUNT,
                pull_request.base.commit,
                f"^{self.default_branch.commit}",
            )
        )

    # %% what one changes

    def own_change_of(self, *, pull_request: OpenPullRequest) -> OwnChange:
        """
        :param pull_request: An open pull request.
        :return: What it changes since it left the branch it is opened on, or else the
            default branch once that has landed.
        """
        parent = self.declared_parent_of(pull_request=pull_request)
        if parent is not None:
            base_commit = parent.head.commit
        elif self.commits_of_abandoned_base(pull_request=pull_request):
            base_commit = pull_request.base.commit
        else:
            base_commit = self.default_branch.commit
        return self._change_since(commit=base_commit, pull_request=pull_request)

    def whole_change_of(self, *, pull_request: OpenPullRequest) -> OwnChange:
        """
        :param pull_request: An open pull request.
        :return: What it changes together with everything it builds on.
        """
        return self.whole_changes[pull_request.number]

    @cached_property
    def whole_changes(self) -> dict[int, OwnChange]:
        """
        By the number of each pull request, what it changes together with everything it
        builds on.
        """
        return {
            pull_request.number: self._change_since(
                commit=self.default_branch.commit, pull_request=pull_request
            )
            for pull_request in self.pull_requests
        }

    def _change_since(self, *, commit: str, pull_request: OpenPullRequest) -> OwnChange:
        """
        :param commit: A commit the pull request builds on.
        :param pull_request: An open pull request.
        :return: What its branch changes since it left the line of that commit.
        """
        head_commit = pull_request.head.commit
        return OwnChange(
            git=self.git,
            base_commit=self.git.merge_base(first=commit, second=head_commit),
            head_commit=head_commit,
        )

    @cached_property
    def default_branch_lines(self) -> frozenset[str]:
        """
        The telling lines of every file of the default branch.
        """
        return CommitText(git=self.git, commit=self.default_branch.commit).lines()

    def landed_since(self, *, commit: str, paths: tuple[str, ...]) -> tuple[str, ...]:
        """
        :param commit: A commit of the default branch.
        :param paths: The files asked about.
        :return: The subject of each landing on the default branch since then that
            changed one of them, the latest first.
        """
        return tuple(
            self.git.run(
                "log",
                GitOption.FIRST_PARENT,
                GitOption.SUBJECT_FORMAT,
                f"{commit}..{self.default_branch.commit}",
                GitOption.END_OF_OPTIONS,
                *paths,
            ).splitlines()
        )
