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
    What a build publishes of some repositories.
    """

    published_repositories: tuple[Repository, ...]
    """
    The repositories published, in the order they are listed.
    """

    unreadable_repositories: tuple[Repository, ...] = ()
    """
    The repositories left out since GitHub did not say who can read them.
    """

    private_repositories: tuple[Repository, ...] = ()
    """
    The repositories left out since GitHub said they are private.
    """

    @property
    def left_out_repositories(self) -> tuple[Repository, ...]:
        """
        Every repository not published.
        """
        return self.private_repositories + self.unreadable_repositories


class PublicationScope(Interface):
    """
    Decides, before any repository's notes are fetched, which ones a build publishes.
    """

    @abstractmethod
    def select(self, *, repositories: tuple[Repository, ...]) -> PublicationSelection:
        """
        :param repositories: The repositories a hub file lists or a plan names.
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
        by_visibility: dict[RepositoryVisibility, list[Repository]] = {
            visibility: [] for visibility in RepositoryVisibility
        }
        for repository in repositories:
            visibility = RepositoryVisibility.read_from(
                github=self.github, repository=repository
            )
            by_visibility[visibility].append(repository)
        return PublicationSelection(
            published_repositories=tuple(by_visibility[RepositoryVisibility.PUBLIC]),
            unreadable_repositories=tuple(
                by_visibility[RepositoryVisibility.UNREADABLE]
            ),
            private_repositories=tuple(by_visibility[RepositoryVisibility.PRIVATE]),
        )


@dataclass(frozen=True, kw_only=True)
class EveryRepository(PublicationScope):
    """
    Publishes every listed repository, private ones in full, for a site only this
    computer serves.
    """

    def select(self, *, repositories: tuple[Repository, ...]) -> PublicationSelection:
        return PublicationSelection(published_repositories=repositories)
