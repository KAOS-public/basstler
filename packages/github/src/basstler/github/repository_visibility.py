"""
Who can read a repository, as GitHub's repository resource says.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from basstler.github.client import (
    GitHubAttemptReader,
    GitHubResponse,
    GitHubRestClient,
    HttpMethod,
)
from basstler.github.exceptions import GitHubCallFailed, GitHubUnreachableError
from basstler.github.repository import HasRepository, Repository
from basstler.github.repository_details import RepositoryDetailsRead


class RepositoryVisibility(StrEnum):
    """
    Who can read a repository, as far as this run could tell.
    """

    PUBLIC = "public"
    """
    Anybody can read it.
    """

    PRIVATE = "private"
    """
    Only the people and tokens granted access can read it.
    """

    UNREADABLE = "unreadable"
    """
    GitHub refused to say, or could not be reached.
    """

    @classmethod
    def read_from(
        cls, *, github: GitHubAttemptReader, repository: Repository
    ) -> RepositoryVisibility:
        """
        :param github: What answers the repository's resource.
        :param repository: The repository to look up.
        :return: Who can read it.
        """
        return VisibilityReading.read(github=github, repository=repository).visibility

    @classmethod
    def read_from_fork(
        cls, *, github: GitHubAttemptReader, upstream: Repository, fork: Repository
    ) -> RepositoryVisibility:
        """
        :param github: What answers the fork's resource.
        :param upstream: The repository to look up.
        :param fork: A repository forked from *upstream*.
        :return: Who can read *upstream*, as *fork*'s resource reports it; unreadable
            when that resource is refused, does not say, or names another parent.
        """
        details = RepositoryDetailsRead(repository=fork).attempt(client=github).resource
        if details is None or details.parent is None:
            return cls.UNREADABLE
        if details.parent.is_private is None:
            return cls.UNREADABLE
        if details.parent.default_branch.repository != upstream:
            return cls.UNREADABLE
        return cls.PRIVATE if details.parent.is_private else cls.PUBLIC


@dataclass(frozen=True, kw_only=True)
class VisibilityReading(HasRepository):
    """
    What asking GitHub who can read a repository found.
    """

    visibility: RepositoryVisibility
    """
    Who can read it.
    """

    failure: GitHubCallFailed | None = None
    """
    Why GitHub did not say, ``None`` unless :attr:`RepositoryVisibility.UNREADABLE`.
    """

    @classmethod
    def read(
        cls, *, github: GitHubAttemptReader, repository: Repository
    ) -> VisibilityReading:
        """
        :param github: What answers the repository's resource.
        :param repository: The repository to look up.
        :return: Who can read it, or why that could not be read.
        """
        answer = RepositoryDetailsRead(repository=repository).attempt(client=github)
        if answer.resource is None:
            return cls(
                repository=repository,
                visibility=RepositoryVisibility.UNREADABLE,
                failure=answer.response.failure,
            )
        return cls(
            repository=repository,
            visibility=RepositoryVisibility.PRIVATE
            if answer.resource.is_private
            else RepositoryVisibility.PUBLIC,
        )


@dataclass(frozen=True, kw_only=True)
class ReaderWithoutCredential(GitHubAttemptReader):
    """
    Stands in for GitHub when no token is available, answering every read as unreachable
    so visibility reads as unknown.
    """

    def attempt_get(self, *, path: str) -> GitHubResponse:
        return GitHubResponse(
            body=None,
            failure=GitHubUnreachableError(
                method=HttpMethod.GET, path=path, reason="no GitHub token is available"
            ),
        )

    @classmethod
    def client_from_environment_or_this(cls) -> GitHubAttemptReader:
        """
        :return: A client with the environment's credential, or this stand-in when the
            environment has none.
        """
        client = GitHubRestClient()
        return client if client.found_credential is not None else cls()
