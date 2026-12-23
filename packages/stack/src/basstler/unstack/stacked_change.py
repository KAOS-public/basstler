"""
Open pull requests stacked on others, each with its own change and what lies below it.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property

from basstler.git.commands import HasGitCommandRunner
from basstler.git.commit import GitCommit
from basstler.github.rest_models import PullRequestEnd, RestPullRequestSummary
from basstler.unstack.exceptions import PullRequestNotStackedError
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

    @property
    def start(self) -> GitCommit:
        """
        The commit the bottom one of the stack starts from.
        """
        return (*self.below, self)[0].own_change.base_commit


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

    def stacked_change(self, *, number: int) -> StackedChange:
        """
        :param number: The number of a pull request.
        :return: It with its own change and those below it.
        :raises PullRequestNotStackedError: If it is on no other open pull request.
        """
        found = [change for change in self.stacked if change.number == number]
        if not found:
            raise PullRequestNotStackedError(pull_request_number=number)
        return found[0]

    def change_of(self, *, pull_request: RestPullRequestSummary) -> StackedChange:
        """
        :param pull_request: One of :attr:`pull_requests`, whose bases form no circle.
        :return: Its own change, with those below it as their branches are now.
        """
        parent = self.parent_of(pull_request=pull_request)
        lower = None if parent is None else self.change_of(pull_request=parent)
        return StackedChange(
            pull_request=pull_request,
            own_change=self.own_change_of(
                pull_request=pull_request, head_commit=pull_request.head.commit
            ),
            below=() if lower is None else (*lower.below, lower),
        )

    def held_change_of(
        self, *, pull_request: RestPullRequestSummary, head_commit: str
    ) -> StackedChange:
        """
        :param pull_request: One of :attr:`pull_requests`, whose bases form no circle.
        :param head_commit: A commit of its branch.
        :return: Its own change up to that commit, with those below it as that commit
            holds them, however their branches moved since.
        """
        parent = self.parent_of(pull_request=pull_request)
        lower = (
            None
            if parent is None
            else self.held_change_of(
                pull_request=parent,
                head_commit=self.git.merge_base(
                    first=parent.head.commit, second=head_commit
                ),
            )
        )
        return StackedChange(
            pull_request=pull_request,
            own_change=self.own_change_of(
                pull_request=pull_request, head_commit=head_commit
            ),
            below=() if lower is None else (*lower.below, lower),
        )

    def own_change_of(
        self, *, pull_request: RestPullRequestSummary, head_commit: str
    ) -> OwnChange:
        """
        :param pull_request: One of :attr:`pull_requests`.
        :param head_commit: A commit of its branch.
        :return: What the branch changes up to that commit since it left the branch it
            is opened on, without what it merged from the default branch.
        """
        parent = self.parent_of(pull_request=pull_request)
        landed = self.git.merge_base(
            first=self.default_branch.commit, second=head_commit
        )
        left_at = landed
        if parent is not None:
            left_at = self.git.merge_base(first=parent.head.commit, second=head_commit)
        merged = OwnChange(
            git=self.git,
            base_commit=GitCommit(
                object_hash=self.git.merge_base(first=landed, second=left_at)
            ),
            head_commit=GitCommit(object_hash=landed),
        )
        base_commit = GitCommit(object_hash=left_at)
        if merged.base_commit != merged.head_commit:
            base_commit = merged.apply_to(
                target=base_commit, message=f"Merge {self.default_branch.name}"
            ).commit
        return OwnChange(
            git=self.git,
            base_commit=base_commit,
            head_commit=GitCommit(object_hash=head_commit),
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
