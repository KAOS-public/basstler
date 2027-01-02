"""
The requests GitHub's pull request endpoints read.
"""

from __future__ import annotations

from typing import Any

from krrood.patterns.called_positionally import called_positionally

from basstler.git.branch import Branch
from basstler.class_property import classproperty
from pydantic import field_serializer

from basstler.github.client import GitHubWrite, HttpMethod
from basstler.github.issue import IssueWrite
from basstler.github.pull_request_ends import PullRequestOpening
from basstler.github.repository import Repository

# %% opening a pull request


class NewPullRequest(GitHubWrite, PullRequestOpening):
    """
    A pull request that does not exist yet, opened on its base's repository.
    """

    draft: bool = True
    """
    Whether it opens as a draft, which a pull request stays until its author has
    reviewed it themselves.
    """

    @classproperty
    def method(cls) -> HttpMethod:
        return HttpMethod.POST

    @property
    def path(self) -> str:
        return self.branches.base.repository.pull_requests_path

    def to_json(self) -> dict[str, Any]:
        """
        :meth:`GitHubWrite.to_json`, each of :attr:`branches` under a key of its own, as
        the base's repository names it.
        """
        payload = super().to_json()
        del payload["branches"]
        return payload | {
            "base": self.branches.base.name,
            "head": self.branches.base.repository.head_name(head=self.branches.head),
        }


# %% editing a pull request


class PullRequestDescription(IssueWrite):
    """
    A pull request's new description, leaving everything else about it unchanged.
    """

    body: str
    """
    The description, in Markdown.
    """

    @classproperty
    def method(cls) -> HttpMethod:
        return HttpMethod.PATCH

    @property
    def path(self) -> str:
        return self.repository.pull_request_path(number=self.number)


class PullRequestBase(IssueWrite):
    """
    The branch a pull request merges into, changed, leaving everything else about it
    unchanged.
    """

    base: Branch[Repository]
    """
    The branch it is to merge into, of the repository it is opened on.
    """

    @classproperty
    def method(cls) -> HttpMethod:
        return HttpMethod.PATCH

    @property
    def path(self) -> str:
        return self.repository.pull_request_path(number=self.number)

    @called_positionally
    @field_serializer("base")
    def _base_name(self, base: Branch[Repository]) -> str:
        """
        :param base: :attr:`base`.
        :return: Its name, as the endpoint takes it.
        """
        return base.name
