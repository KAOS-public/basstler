"""
Whether a place may hold a person's answers, which nobody else is to read.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from basstler.git.commands import GitCommandRunner
from basstler.git_subcommand import GitSubcommand
from basstler.github.client import GitHubAttemptReader
from basstler.github.repository import GitHubAddress, Repository
from basstler.github.repository_visibility import (
    ReaderWithoutCredential,
    RepositoryVisibility,
)
from basstler.locations import WorkspaceLocation
from basstler.plan_site.exceptions import AnswerFolderRefused
from basstler.plan_site.locations import GitRepositoryLocation
from basstler.repository_address import RepositoryAddress

# %% the check


@dataclass(frozen=True, kw_only=True)
class AnswerFolderCheck:
    """
    Finds out whether a log of answers could end up in a public repository.
    """

    log_path: Path
    """
    The log, which need not exist yet.
    """

    github: GitHubAttemptReader = field(
        default_factory=ReaderWithoutCredential.client_from_environment_or_this
    )
    """
    What answers each repository's resource, which says who can read it.
    """

    @property
    def real_folder(self) -> Path:
        """
        The folder the log is written in, wherever links lead.
        """
        return self.log_path.resolve().parent

    @property
    def checkout(self) -> Path | None:
        """
        The innermost git checkout or bare repository :attr:`real_folder` lies in,
        ``None`` outside any.
        """
        place = self.real_folder
        return next(
            (
                directory
                for directory in (place, *place.parents)
                if self.holds_repository(directory=directory)
            ),
            None,
        )

    @staticmethod
    def holds_repository(*, directory: Path) -> bool:
        """
        :param directory: A directory.
        :return: Whether it is the root of a checkout, or a bare repository itself.
        """
        if (directory / WorkspaceLocation.GIT_DIRECTORY).exists():
            return True
        return (directory / GitRepositoryLocation.HEAD).is_file() and (
            directory / GitRepositoryLocation.OBJECTS
        ).is_dir()

    def refuse_folder_others_may_read(self) -> None:
        """
        :raises AnswerFolderRefused: If the log lies in a checkout of a public
            repository, or of one nobody can say is private.
        """
        checkout = self.checkout
        if checkout is None:
            return
        visibilities = {
            repository: self.visibility_of(repository=repository)
            for repository in self.repositories_of(checkout=checkout)
        }
        if set(visibilities.values()) == {RepositoryVisibility.PRIVATE}:
            return
        public = (
            repository
            for repository, visibility in visibilities.items()
            if visibility is RepositoryVisibility.PUBLIC
        )
        raise AnswerFolderRefused(
            folder=self.real_folder,
            checkout=checkout,
            public_repository=next(public, None),
        )

    def visibility_of(self, *, repository: Repository | None) -> RepositoryVisibility:
        """
        :param repository: A repository on GitHub, ``None`` for one elsewhere.
        :return: Who can read it.
        """
        if repository is None:
            return RepositoryVisibility.UNREADABLE
        return RepositoryVisibility.read_from(github=self.github, repository=repository)

    @staticmethod
    def repositories_of(*, checkout: Path) -> tuple[Repository | None, ...]:
        """
        :param checkout: A git checkout or a bare repository.
        :return: The repository on GitHub each of its remotes points at, ``None`` for a
            remote elsewhere.
        """
        git = GitCommandRunner(working_directory=checkout)
        github_host = urlsplit(GitHubAddress.WEB).hostname
        places = (
            RepositoryAddress(text=git.remote_address(remote=remote)).on_host
            for remote in git.attempt(GitSubcommand.REMOTE).output.splitlines()
        )
        return tuple(
            Repository.parse(text=place.removeprefix(f"{github_host}/"))
            if place.startswith(f"{github_host}/")
            else None
            for place in places
        )
