"""
Open pull requests stacked on others, each with its own change and what lies below it.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property

from basstler.git.commands import HasGitCommandRunner
from basstler.git.commit import GitCommit
from basstler.github.rest_models import PullRequestEnd, RestPullRequestSummary
from basstler.unstack.own_change import OwnChange

# %% one pull request in its place


@dataclass(frozen=True, kw_only=True)
class StackedChange:
    """
    An open pull request's own change, and the open ones between it and the default
    branch.
    """

    pull_request: RestPullRequestSummary
    """
    The pull request.
    """

    own_change: OwnChange
    """
    What it changes since it left the branch it is opened on.
    """

    below: tuple[StackedChange, ...]
    """
    Every open pull request it is stacked on, the bottom one first.
    """

    @property
    def number(self) -> int:
        """
        The pull request's number.
        """
        return self.pull_request.number


# %% all of them


@dataclass(frozen=True, kw_only=True)
class OpenStacks(HasGitCommandRunner):
    """
    Every open pull request of a repository, whose commits :attr:`git`'s clone holds.
    """

    pull_requests: tuple[RestPullRequestSummary, ...]
    """
    The open pull requests.
    """

    default_branch: PullRequestEnd
    """
    The branch everything lands on, at the commit it is at.
    """

    @property
    def default_branch_commit(self) -> GitCommit:
        """
        The commit the default branch is at.
        """
        return GitCommit(object_hash=self.default_branch.commit)

    @cached_property
    def by_branch_name(self) -> dict[str, RestPullRequestSummary]:
        """
        The open pull request opened from each branch, the first one of several.
        """
        return {
            pull_request.head.name: pull_request
            for pull_request in sorted(
                self.pull_requests, key=lambda one: one.number, reverse=True
            )
        }

    @cached_property
    def stacked(self) -> tuple[StackedChange, ...]:
        """
        Every pull request opened on the branch of another open one, by number.
        """
        return tuple(
            change
            for pull_request in sorted(self.pull_requests, key=lambda one: one.number)
            if (change := self.change_of(pull_request=pull_request)).below
        )

    def change_of(self, *, pull_request: RestPullRequestSummary) -> StackedChange:
        """
        :param pull_request: One of :attr:`pull_requests`, whose bases form no circle.
        :return: Its own change, with those below it.
        """
        parent = self.parent_of(pull_request=pull_request)
        below: tuple[StackedChange, ...] = ()
        start = self.default_branch.commit
        if parent is not None:
            lower = self.change_of(pull_request=parent)
            below = (*lower.below, lower)
            start = parent.head.commit
        head = pull_request.head.commit
        return StackedChange(
            pull_request=pull_request,
            own_change=OwnChange(
                git=self.git,
                base_commit=GitCommit(
                    object_hash=self.git.merge_base(first=start, second=head)
                ),
                head_commit=GitCommit(object_hash=head),
            ),
            below=below,
        )

    def parent_of(
        self, *, pull_request: RestPullRequestSummary
    ) -> RestPullRequestSummary | None:
        """
        :param pull_request: One of :attr:`pull_requests`.
        :return: The open pull request whose branch it is opened on, if any.
        """
        if pull_request.base.name == self.default_branch.name:
            return None
        return self.by_branch_name.get(pull_request.base.name)
