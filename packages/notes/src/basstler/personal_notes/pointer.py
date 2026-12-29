"""
The pointer a notes branch holds when the notes live in a repository of their own:
reading it, and recording the repository it names for every later notes command.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from basstler.credential_redaction import CredentialRedaction
from basstler.git_vocabulary.option import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.reference import ReferenceNamespace
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteSubcommand
from basstler.github.repository import Repository
from basstler.locations import ProjectLocation
from basstler.repository_address import RepositoryAddress
from basstler.shell_configuration import (
    FetchedBranchReference,
    PersonalNotesSetting,
    PersonalNotesSettingSource,
)
from basstler.text_file import TextFile

NOTES_REPOSITORY_POINTER_KEY = "notes.repository"
"""
The key naming the notes repository in the pointer on ``origin``'s notes branch, which
the shell configuration's ``NOTES_REPOSITORY_POINTER_KEY`` spells the same.
"""

# %% what a pointer says


class PointerState(StrEnum):
    """
    What is known of a pointer, each value one session-start.sh reads as the shell
    configuration's ``NOTES_REPOSITORY_POINTER_STATE``.
    """

    OVERRIDDEN = "overridden"
    """
    A setting names the notes remote, so the pointer was not read.
    """

    NOT_READ = "not-read"
    """
    The notes branch could not be fetched, so the last record stands.
    """

    ORIGIN_SILENT = "origin-silent"
    """
    Origin did not answer within the network timeout, so the last record stands.
    """

    NONE = "none"
    """
    The notes branch holds no pointer.
    """

    NAMES_ANOTHER_REPOSITORY = "followed"
    """
    It names the repository the notes live in.
    """

    NAMES_ITS_OWN_REPOSITORY = "names-origin"
    """
    It names the repository that holds it, so it moves the notes nowhere.
    """

    NAMES_NO_OTHER_REPOSITORY = "unreadable"
    """
    It holds no repository's address, or one of the same name at another address.
    """


@dataclass(frozen=True, kw_only=True)
class NotesRepositoryPointer:
    """
    What a notes branch says about where the notes live.
    """

    state: PointerState
    """
    What is known of it.
    """

    repository_address: str | None = None
    """
    The URL or the remote of the clone it names, ``None`` where it names none or was not
    read.
    """

    @classmethod
    def at_commit(
        cls, *, git: GitCommandRunner, commit: GitCommit, remote: str
    ) -> NotesRepositoryPointer:
        """
        :param git: The clone that fetched the commit.
        :param commit: A commit of the notes branch.
        :param remote: The remote that served it, a name or a URL.
        :return: The pointer the commit holds.
        """
        pointer = f"{commit}:{ProjectLocation.NOTES_REPOSITORY_POINTER.as_posix()}"
        if not git.attempt(
            GitSubcommand.CAT_FILE, GitOption.OBJECT_EXISTS, pointer
        ).succeeded:
            return cls(state=PointerState.NONE)
        pointed = git.attempt(
            GitSubcommand.CONFIGURATION,
            GitOption.BLOB,
            pointer,
            GitOption.GET,
            NOTES_REPOSITORY_POINTER_KEY,
            strip_output=False,
        ).output.rstrip("\n")
        configured_url = git.configured_remote_url(remote=pointed)
        served_url = git.configured_remote_url(remote=remote) or remote
        if pointed != served_url and not RepositoryAddress(
            text=pointed
        ).can_be_pointed_to(configured_url=configured_url):
            return cls(state=PointerState.NAMES_NO_OTHER_REPOSITORY)
        return cls(
            state=cls._state_of(
                pointed_url=configured_url or pointed, served_url=served_url
            ),
            repository_address=pointed,
        )

    @staticmethod
    def _state_of(*, pointed_url: str, served_url: str) -> PointerState:
        """
        :param pointed_url: The URL of the repository a pointer names.
        :param served_url: The URL of the repository that holds the pointer.
        :return: How the two are related.
        """
        if pointed_url == served_url or RepositoryAddress(
            text=pointed_url
        ).names_the_same_repository_as(other=RepositoryAddress(text=served_url)):
            return PointerState.NAMES_ITS_OWN_REPOSITORY
        if all(
            Repository.names_a_repository(url=url) for url in (pointed_url, served_url)
        ) and Repository.from_remote_url(url=pointed_url) == Repository.from_remote_url(
            url=served_url
        ):
            return PointerState.NAMES_NO_OTHER_REPOSITORY
        return PointerState.NAMES_ANOTHER_REPOSITORY

    @property
    def shown_repository_address(self) -> str | None:
        """
        :attr:`repository_address` without any credential.
        """
        if self.repository_address is None:
            return None
        return CredentialRedaction.from_environment().redacted(
            text=self.repository_address
        )

    @property
    def holds_credential(self) -> bool:
        """
        Whether :attr:`repository_address` holds a credential.
        """
        return self.shown_repository_address != self.repository_address


# %% following it


@dataclass(frozen=True, kw_only=True)
class NotesRepositoryPointerFollower:
    """
    Reads the pointer of a clone's origin and records the repository it names.
    """

    git: GitCommandRunner
    """
    The clone.
    """

    environment: Mapping[str, str]
    """
    The environment the notes settings' variables are read from.
    """

    origin: str = PersonalNotesSetting.REMOTE.default
    """
    The remote whose notes branch holds the pointer.
    """

    def follow(self) -> NotesRepositoryPointer:
        """
        Fetch origin's notes branch into
        :attr:`FetchedBranchReference.NOTES_REPOSITORY_POINTER` and record the
        repository its pointer names, forgetting the one recorded before.

        :return: The pointer, unread where a setting names the notes remote.
        :raises OSError: If the clone's git directory cannot be written.
        """
        if self._remote_is_configured():
            return NotesRepositoryPointer(state=PointerState.OVERRIDDEN)
        reference = FetchedBranchReference.NOTES_REPOSITORY_POINTER
        branch_name = PersonalNotesSetting.BRANCH.resolve(
            project_root=self.git.working_directory, environment=self.environment
        )
        fetched = self.git.attempt(
            RemoteSubcommand.FETCH,
            GitOption.QUIET,
            GitOption.NO_WRITE_FETCH_HEAD,
            GitOption.END_OF_OPTIONS,
            self.origin,
            f"+{ReferenceNamespace.BRANCHES}/{branch_name}:{reference}",
        )
        if fetched.timed_out:
            return NotesRepositoryPointer(state=PointerState.ORIGIN_SILENT)
        if not fetched.succeeded:
            return NotesRepositoryPointer(state=PointerState.NOT_READ)
        pointer = NotesRepositoryPointer.at_commit(
            git=self.git,
            commit=self.git.commit_at(
                revision=UnresolvedRevision(expression=reference)
            ),
            remote=self.origin,
        )
        self._record(pointer=pointer)
        return pointer

    def _remote_is_configured(self) -> bool:
        """
        :return: Whether git config or the environment names the notes remote.
        """
        source = PersonalNotesSetting.REMOTE.resolve_with_source(
            project_root=self.git.working_directory, environment=self.environment
        ).source
        return source in (
            PersonalNotesSettingSource.GIT_CONFIGURATION,
            PersonalNotesSettingSource.ENVIRONMENT_VARIABLE,
        )

    def _record(self, *, pointer: NotesRepositoryPointer) -> None:
        """
        :param pointer: The pointer just read. The record of another repository is moved
            into place whole, so no other session finds it missing.
        """
        record = PersonalNotesSetting.REMOTE.pointer_record_file(
            project_root=self.git.working_directory
        )
        if pointer.state is not PointerState.NAMES_ANOTHER_REPOSITORY:
            record.unlink(missing_ok=True)
            return
        record.parent.mkdir(parents=True, exist_ok=True)
        written = record.with_name(f"{record.name}.{os.getpid()}")
        TextFile(path=written).write(text=f"{pointer.repository_address}\n")
        written.replace(record)
