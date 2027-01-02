"""
Print where on the personal-notes branch this session's git identity is recorded: the
owner's at :attr:`ProjectLocation.GIT_IDENTITY`, a collaborator's under
:attr:`PersonalNotesProjectLocation.CONTRIBUTOR_GIT_IDENTITIES`, named by their login,
and nothing where GitHub does not say which of them the session is.

Usage::

    "${BASSTLER_PYTHON}" -m basstler.personal_notes.git_identity

With ``notes-commit-author <checkout> <remote>``, print whom a commit in that checkout of
the branch, which the remote served, is made as: a name, a tab and an address, or nothing.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from cyclopts import App

from basstler.exit_codes import StackExitCode
from basstler.git_configuration import GitConfigurationKey, SharedConfigurationScope
from basstler.git_option import GitOption
from basstler.git.commands import (
    GitCommandResult,
    GitCommandRunner,
    TransientGitSetting,
)
from basstler.git_subcommand import GitLogicalVariable, GitSubcommand
from basstler.github.account import GitHubAccount
from basstler.github.client import GitHubAttemptClient, GitHubPath, GitHubRestClient
from basstler.github.repository import Repository
from basstler.locations import ClaudeCodeVariable, ProjectLocation
from basstler.personal_notes.locations import PersonalNotesProjectLocation
from basstler.git.personal_notes import PersonalNotesBranch
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

UNSET_KEY_STATUS = 1
"""
What ``git config --get`` exits with for a key the configuration does not set.
"""

# %% who a commit is authored by


@dataclass(frozen=True, kw_only=True)
class CommitAuthor:
    """
    Who git writes as a commit's author, as git itself holds it.
    """

    name: str
    """
    The author's name.
    """

    email: str
    """
    What git takes for the author's address, which need not be an email address.
    """

    def __str__(self) -> str:
        """:return: The author as git writes a commit's author."""
        return f"{self.name} <{self.email}>"

    @classmethod
    def in_force(cls, *, git: GitCommandRunner) -> CommitAuthor | None:
        """
        :param git: The clone a commit would be made in.
        :return: Who the commit would be authored by, whatever sets it, ``None`` where
            git cannot tell.
        """
        author = git.attempt(GitSubcommand.VARIABLE, GitLogicalVariable.AUTHOR_IDENTITY)
        if not author.succeeded:
            return None
        # The line ends in when the commit would be made, after the address.
        name_and_address, _, _ = author.output.rpartition(">")
        name, _, address = name_and_address.rpartition(" <")
        return cls(name=name, email=address)

    @classmethod
    def from_configuration(
        cls, *, git: GitCommandRunner, configuration: str
    ) -> CommitAuthor | None:
        """
        :param git: Any clone, whose git parses the text.
        :param configuration: A text in the form of a git configuration file.
        :return: The author it sets, ``None`` where it lacks a name or an address.
        :raises GitCommandFailed: If the text has another form.
        """
        with TemporaryDirectory() as directory:
            file = Path(directory) / "identity"
            TextFile(path=file).write(text=f"{configuration}\n")
            settings = cls.settings_in(GitOption.FILE, file.as_posix(), git=git)
        for setting in settings:
            if setting.exit_status != UNSET_KEY_STATUS:
                setting.raise_if_failed()
        name, address = (setting.output for setting in settings)
        if not name or not address:
            return None
        return cls(name=name, email=address)

    @staticmethod
    def settings_in(*source: str, git: GitCommandRunner) -> list[GitCommandResult]:
        """
        :param source: The options naming the one configuration to read.
        :param git: The clone it is read in.
        :return: What git answers for the author's name and address, in that order.
        """
        return [
            git.attempt(GitSubcommand.CONFIGURATION, *source, GitOption.GET, key)
            for key in (GitConfigurationKey.USER_NAME, GitConfigurationKey.USER_EMAIL)
        ]

    @classmethod
    def is_chosen(cls, *, git: GitCommandRunner) -> bool:
        """
        :param git: The clone a commit would be made in.
        :return: Whether the clone's settings or the command's name an author, which
            those every clone on the computer shares do not count for.
        """
        for setting in cls.settings_in(GitOption.SHOW_SCOPE, git=git):
            scope, _, value = setting.output.partition("\t")
            if setting.exit_status == UNSET_KEY_STATUS or (
                setting.succeeded and (not value or scope in SharedConfigurationScope)
            ):
                return False
        return True

    @classmethod
    def recorded_for_notes_commit(
        cls, *, checkout: GitCommandRunner, remote: str, client: GitHubAttemptClient
    ) -> CommitAuthor | None:
        """
        :param checkout: The checkout of the notes branch the commit is made in.
        :param remote: The remote that served the branch.
        :param client: Asks GitHub whose credential the session holds.
        :return: The author recorded there for the account the session works as,
            ``None`` where the person chose one, the account is unknown, or none is
            recorded that git takes.
        """
        if cls.is_chosen(git=checkout):
            return None
        record = GitIdentityRecord.from_session(
            project_root=checkout.working_directory,
            environment=os.environ,
            client=client,
            remote=remote,
        )
        if record.is_account_unknown:
            return None
        file = checkout.working_directory / record.path
        recorded = cls.settings_in(GitOption.FILE, file.as_posix(), git=checkout)
        name, address = (setting.output for setting in recorded)
        if not name or not address:
            return None
        author = cls(name=name, email=address)
        committing = author.configure(git=checkout)
        identities = [
            committing.attempt(GitSubcommand.VARIABLE, identity)
            for identity in GitLogicalVariable
        ]
        return author if all(identity.succeeded for identity in identities) else None

    def configure(self, *, git: GitCommandRunner) -> GitCommandRunner:
        """
        :param git: The clone to commit in.
        :return: A runner whose commits are this author's, but for what the environment's
            ``GIT_AUTHOR_*`` and ``GIT_COMMITTER_*`` name.
        """
        return replace(
            git,
            settings=(
                *git.settings,
                TransientGitSetting(key=GitConfigurationKey.USER_NAME, value=self.name),
                TransientGitSetting(
                    key=GitConfigurationKey.USER_EMAIL, value=self.email
                ),
            ),
        )


# %% whose identity applies


@dataclass(frozen=True, kw_only=True)
class GitIdentityRecord:
    """
    Which identity file on the notes branch belongs to the account a session works as.
    """

    notes_repository: Repository | None
    """
    The repository holding the notes branch, ``None`` when its remote names no GitHub
    repository.
    """

    login: str | None
    """
    The GitHub login the session's credential belongs to, ``None`` when it is unknown or
    there is no notes repository to compare it with.
    """

    @classmethod
    def from_session(
        cls,
        *,
        project_root: Path,
        environment: Mapping[str, str],
        client: GitHubAttemptClient,
        remote: str | None = None,
    ) -> GitIdentityRecord:
        """
        :param project_root: The clone whose notes settings are read.
        :param environment: The environment the notes settings are read from.
        :param client: Asks GitHub whose credential the session holds.
        :param remote: The remote the notes came from, by default the one that served
            those the clone holds.
        :return: The record for the account the session works as; GitHub is asked only
            when the notes are on a GitHub repository, whose owner a login is compared
            with.
        """
        git = GitCommandRunner(working_directory=project_root)
        notes_remote = (
            remote
            or PersonalNotesBranch.from_clone(
                git=git, environment=environment
            ).serving_remote()
        )
        notes_url = git.configured_remote_url(remote=notes_remote) or notes_remote
        if not Repository.names_a_repository(url=notes_url):
            return cls(notes_repository=None, login=None)
        notes_repository = Repository.from_remote_url(url=notes_url)
        if not client.has_credential:
            return cls(notes_repository=notes_repository, login=None)
        # A failed read has no body, so it names no account either.
        account = GitHubAccount.from_json_if_valid(
            data=client.attempt_get(path=str(GitHubPath.AUTHENTICATED_USER)).body
        )
        return cls(
            notes_repository=notes_repository,
            login=None if account is None else account.login,
        )

    @property
    def is_account_unknown(self) -> bool:
        """
        Whether the notes have an owner, and GitHub has not said whether the session
        works as them.
        """
        return self.notes_repository is not None and self.login is None

    @property
    def is_owner(self) -> bool:
        """
        Whether the session works as the notes repository's owner.

        Also true when either side is unknown, so a notes branch nothing can attribute
        keeps the one identity it always had.
        """
        if self.notes_repository is None or self.login is None:
            return True
        return self.is_confirmed_owner

    @property
    def is_confirmed_owner(self) -> bool:
        """
        Whether GitHub names the session's account as the notes repository's owner;
        false when either side is unknown.
        """
        if self.notes_repository is None or self.login is None:
            return False
        return self.notes_repository.owner.casefold() == self.login.casefold()

    @property
    def path(self) -> PurePosixPath:
        """
        The identity file's path on the notes branch, ``/``-separated on every platform.
        """
        if self.is_owner:
            return PurePosixPath(ProjectLocation.GIT_IDENTITY)
        return (
            PurePosixPath(PersonalNotesProjectLocation.CONTRIBUTOR_GIT_IDENTITIES)
            / self.login
        )


# %% the command line

app = App(help=__doc__)
"""
The command.
"""


@app.default
def print_git_identity_path() -> StackExitCode:
    """
    Print the path of the identity file that belongs to this session's account, or
    nothing where GitHub does not say which account that is.

    :return: :attr:`StackExitCode.SUCCESS`.
    """
    project_root = Path(
        os.environ.get(ClaudeCodeVariable.PROJECT_DIRECTORY, Path.cwd())
    )
    record = GitIdentityRecord.from_session(
        project_root=project_root, environment=os.environ, client=GitHubRestClient()
    )
    if not record.is_account_unknown:
        logger.info(str(record.path))
    return StackExitCode.SUCCESS


@app.command
def notes_commit_author(checkout: Path, remote: str) -> StackExitCode:
    """
    Print the name and address a notes commit takes from the notes, or nothing.

    :param checkout: The checkout of the notes branch the commit is made in.
    :param remote: The remote that served the branch.
    :return: :attr:`StackExitCode.SUCCESS`.
    """
    author = CommitAuthor.recorded_for_notes_commit(
        checkout=GitCommandRunner(working_directory=checkout),
        remote=remote,
        client=GitHubRestClient.asking_once(),
    )
    if author is not None:
        logger.info(f"{author.name}\t{author.email}")
    return StackExitCode.SUCCESS


if __name__ == "__main__":
    app()
