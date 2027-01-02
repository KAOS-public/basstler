"""
Which of the repositories a hub file lists a site build may publish.
"""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass, field

from krrood.patterns.interface import Interface

from basstler.github.client import GitHubAttemptReader
from basstler.github.repository import Repository
from basstler.github.repository_visibility import (
    ReaderWithoutCredential,
    RepositoryVisibility,
)


@dataclass(frozen=True, kw_only=True)
class PublicationSelection:
    """
    What a build publishes of the repositories a hub file lists.

    It names no repository left out, since a published site and its build's log are
    public.
    """

    published_repositories: tuple[Repository, ...]
    """
    The repositories published, in the order they are listed.
    """

    number_of_unreadable_repositories: int = 0
    """
    How many were left out since GitHub did not say who can read them.
    """


class PublicationScope(Interface):
    """
    Decides, before any repository's notes are fetched, which ones a build publishes.
    """

    @abstractmethod
    def select(self, *, repositories: tuple[Repository, ...]) -> PublicationSelection:
        """
        :param repositories: The repositories the hub file lists.
        :return: Which of them the build publishes.
        """


@dataclass(frozen=True, kw_only=True)
class PublicRepositoriesOnly(PublicationScope):
    """
    Publishes only repositories GitHub says are public, whatever the build's token can
    read.
    """

    github: GitHubAttemptReader = field(
        default_factory=ReaderWithoutCredential.client_from_environment_or_this
    )
    """
    What answers each repository's resource, which says who can read it.
    """

    def select(self, *, repositories: tuple[Repository, ...]) -> PublicationSelection:
        visibilities = {
            repository: RepositoryVisibility.read_from(
                github=self.github, repository=repository
            )
            for repository in repositories
        }
        return PublicationSelection(
            published_repositories=tuple(
                repository
                for repository, visibility in visibilities.items()
                if visibility is RepositoryVisibility.PUBLIC
            ),
            number_of_unreadable_repositories=list(visibilities.values()).count(
                RepositoryVisibility.UNREADABLE
            ),
        )


@dataclass(frozen=True, kw_only=True)
class EveryRepository(PublicationScope):
    """
    Publishes every listed repository, private ones in full, for a site only this
    computer serves.
    """

    def select(self, *, repositories: tuple[Repository, ...]) -> PublicationSelection:
        return PublicationSelection(published_repositories=repositories)
