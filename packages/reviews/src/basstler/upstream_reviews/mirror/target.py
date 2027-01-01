"""
The fork pull request a mirror command is pointed at.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from basstler.git.branch import Branch
from basstler.github.client import GitHubReader
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.rest_models import PullRequestNumber
from basstler.upstream_reviews.exceptions import ForkPullRequestNotFound

# %% the target


@dataclass(frozen=True, kw_only=True)
class ForkPullRequestTarget(ABC):
    """
    A fork pull request a command names, by its number or as the open one of its branch.
    """

    @abstractmethod
    def find(self, *, github: GitHubReader) -> PullRequestReference:
        """
        :param github: What lists the fork's pull requests.
        :return: The fork pull request.
        :raises ForkPullRequestNotFound: If it does not exist.
        """

    @staticmethod
    def from_command_line(
        *, fork: Repository, pull_request: int | None, branch: str | None
    ) -> ForkPullRequestTarget:
        """
        :param fork: The fork the pull request is opened on.
        :param pull_request: The pull request's number, preferred when given.
        :param branch: The fork branch whose open pull request is meant.
        :return: The target the options name.
        :raises ForkPullRequestNotFound: If they name neither.
        """
        if pull_request is not None:
            return NumberedForkPullRequest(
                pull_request=PullRequestReference(repository=fork, number=pull_request)
            )
        if branch is None:
            raise ForkPullRequestNotFound(branch=None, fork=fork)
        return OpenPullRequestOfBranch(branch=Branch(repository=fork, name=branch))


@dataclass(frozen=True, kw_only=True)
class NumberedForkPullRequest(ForkPullRequestTarget):
    """
    A fork pull request named by its number.
    """

    pull_request: PullRequestReference
    """
    The pull request.
    """

    def find(self, *, github: GitHubReader) -> PullRequestReference:
        return self.pull_request


@dataclass(frozen=True, kw_only=True)
class OpenPullRequestOfBranch(ForkPullRequestTarget):
    """
    The open pull request of a fork branch.
    """

    branch: Branch[Repository]
    """
    The fork branch the pull request is opened from.
    """

    def find(self, *, github: GitHubReader) -> PullRequestReference:
        listed = github.get_entries(
            path=self.branch.repository.open_pull_requests_from_branch_path(
                branch=self.branch.name
            )
        )
        if not listed:
            raise ForkPullRequestNotFound(
                branch=self.branch, fork=self.branch.repository
            )
        return PullRequestReference(
            repository=self.branch.repository,
            number=PullRequestNumber.from_json(data=listed[0]).number,
        )
