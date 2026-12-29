"""
Whether the personal notes may hold what only some people can read.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.github.client import GitHubAttemptReader
from basstler.github.repository import Repository
from basstler.github.repository_visibility import RepositoryVisibility


@dataclass(frozen=True, kw_only=True)
class NotesPrivacy:
    """
    Which repositories' contents a notes repository may keep.
    """

    notes_repository: Repository
    """
    The repository whose personal-notes branch would keep them.
    """

    github: GitHubAttemptReader
    """
    Reads who can read either repository.
    """

    def may_keep(self, *, repository: Repository) -> bool:
        """
        :param repository: The repository the contents come from.
        :return: Whether the notes live in that repository, it is public, or the notes
            are private.
        """
        return (
            repository == self.notes_repository
            or RepositoryVisibility.read_from(github=self.github, repository=repository)
            is RepositoryVisibility.PUBLIC
            or RepositoryVisibility.read_from(
                github=self.github, repository=self.notes_repository
            )
            is RepositoryVisibility.PRIVATE
        )
