"""
A repository's branches, kept between two looks so that the next one only fetches what
is new.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Self

from basstler.class_property import classproperty
from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandResult, GitCommandRunner
from basstler.github.login_lending import GitHubLoginLendingRunner
from basstler.github.repository import HasRepository, Repository
from basstler.plan_site.work_observation.commit_history import CommitHistory

# %% the copy


@dataclass(frozen=True, kw_only=True)
class FetchedRepository(HasRepository):
    """
    A bare copy of one repository, every branch at the commit last fetched.
    """

    git: GitCommandRunner
    """
    Runs git in the copy, with the viewer's ``gh`` login lent for GitHub.
    """

    address: str
    """
    Where it is fetched from.
    """

    @classproperty
    def default_reference(cls) -> str:
        """
        The reference the repository's default branch is kept under.
        """
        return "refs/basstler/default-branch"

    @classmethod
    def open_in(cls, *, folder: Path, repository: Repository, remote_root: str) -> Self:
        """
        :param folder: The folder holding every copy.
        :param repository: The repository.
        :param remote_root: Where repositories are fetched from, as
            :meth:`Repository.clone_url_under` takes it.
        :return: Its copy, an empty one when there was none.
        """
        directory = folder / repository.full_name.casefold()
        git = GitHubLoginLendingRunner(working_directory=directory)
        if not directory.exists():
            directory.mkdir(parents=True)
            git.run("init", GitOption.QUIET, GitOption.BARE)
        return cls(
            repository=repository,
            git=git,
            address=repository.clone_url_under(root=remote_root),
        )

    def fetch(self) -> GitCommandResult:
        """
        :return: The fetch of every branch, which changes nothing when it fails.
        """
        return self.git.attempt(
            "fetch",
            GitOption.QUIET,
            GitOption.PRUNE,
            GitOption.ATOMIC,
            GitOption.NO_TAGS,
            GitOption.NO_WRITE_FETCH_HEAD,
            GitOption.END_OF_OPTIONS,
            self.address,
            "+refs/heads/*:refs/heads/*",
            f"+HEAD:{self.default_reference}",
        )

    @property
    def was_ever_fetched(self) -> bool:
        """
        Whether the copy holds anything to read.
        """
        return self.git.attempt(
            "rev-parse", GitOption.VERIFY, GitOption.QUIET, self.default_reference
        ).succeeded

    def commit_history(self) -> CommitHistory:
        """
        :raises GitCommandFailed: If the copy was never fetched.
        :return: The commits of every branch.
        """
        return CommitHistory.read_from(
            git=self.git, default_reference=self.default_reference
        )
