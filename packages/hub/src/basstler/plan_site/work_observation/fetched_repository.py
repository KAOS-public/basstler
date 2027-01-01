"""
A repository's branches, kept between two looks so that the next one only fetches what
is new.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Self

from basstler.class_property import classproperty
from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandResult, GitCommandRunner
from basstler.github.login_lending import GitHubLoginLendingRunner
from basstler.github.repository import HasRepository, Repository
from basstler.plan_site.work_observation.commit_history import CommitHistory

# %% the copy


RAW_CHANGE_HASH_POSITION = 3
"""
Where git writes the new object hash among the words before the path.
"""

RAW_CHANGE_START = ":"
"""
What git begins the line of each changed file with.
"""


@dataclass(frozen=True, kw_only=True)
class FileVersion:
    """
    One file as a change left it.
    """

    written_path: str
    """
    Its path as git prints it, which quotes unusual letters.
    """

    object_hash: str
    """
    The object hash of its contents, zeros for a file that was deleted.
    """

    @classmethod
    def changed_in(cls, *, listing: str) -> frozenset[Self]:
        """
        :param listing: What git printed under :attr:`GitOption.RAW_CHANGES`.
        :return: Each file in it.
        """
        return frozenset(
            cls(
                written_path=written_path,
                object_hash=description.split()[RAW_CHANGE_HASH_POSITION],
            )
            for line in listing.splitlines()
            if line.startswith(RAW_CHANGE_START)
            for description, _, written_path in [line.partition("\t")]
        )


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
        git = GitHubLoginLendingRunner(working_directory=directory, is_attended=False)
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

    def versions_changed_by(
        self, *, branch_name: str, base_name: str | None
    ) -> frozenset[FileVersion]:
        """
        :param branch_name: A branch.
        :param base_name: The branch it is merged into, ``None`` for the default one.
        :return: Each file it changes, as it leaves it.
        """
        base = self.default_reference if base_name is None else base_name
        return FileVersion.changed_in(
            listing=self.git.run(
                "diff",
                GitOption.RAW_CHANGES,
                GitOption.NO_ABBREVIATION,
                GitOption.NO_RENAMES,
                f"{base}...{branch_name}",
                GitOption.END_OF_OPTIONS,
            )
        )

    @cached_property
    def versions_landed(self) -> frozenset[FileVersion]:
        """
        Every file as some commit of the default branch left it.
        """
        return FileVersion.changed_in(
            listing=self.git.run(
                "log",
                GitOption.RAW_CHANGES,
                GitOption.NO_ABBREVIATION,
                GitOption.NO_RENAMES,
                GitOption.NO_SHOW_SIGNATURE,
                GitOption.DIFF_WITH_FIRST_PARENT,
                GitOption.FORMAT.join_value(value=""),
                self.default_reference,
                GitOption.END_OF_OPTIONS,
            )
        )

    @cached_property
    def commit_history(self) -> CommitHistory:
        """
        :raises GitCommandFailed: If the copy was never fetched.
        :return: The commits of every branch.
        """
        return CommitHistory.read_from(
            git=self.git, default_reference=self.default_reference
        )
