"""
The pointer origin's notes branch holds when the notes live in a repository of their
own: reading it, and recording the repository it names for every later notes command.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from basstler.credential_redaction import CredentialRedaction
from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner, RemoteSubcommand
from basstler.github.repository import Repository
from basstler.locations import ProjectLocation
from basstler.shell_configuration import (
    FetchedBranchReference,
    PersonalNotesSetting,
    PersonalNotesSettingSource,
)
from basstler.text_file import TextFile

POINTER_KEY = "notes.repository"
"""
The key naming the repository in the pointer, a file in git's config format; the shell
configuration's ``NOTES_REPOSITORY_POINTER_KEY``.
"""

# %% what a pointer says


class PointerState(StrEnum):
    """
    What became of the pointer, as session-start.sh reads it.
    """

    OVERRIDDEN = "overridden"
    """
    A setting names the notes remote, so the pointer was not read.
    """

    NOT_READ = "not-read"
    """
    Origin's notes branch could not be fetched, so the last record stands.
    """

    ORIGIN_SILENT = "origin-silent"
    """
    Origin did not answer within the network timeout, so the last record stands.
    """

    NONE = "none"
    """
    Origin's notes branch holds no pointer.
    """

    FOLLOWED = "followed"
    """
    The pointer names the repository the notes are now read from.
    """

    NAMES_ORIGIN = "names-origin"
    """
    The pointer names origin itself, which is refused.
    """

    UNREADABLE = "unreadable"
    """
    The pointer names no repository.
    """

    POINTS_ON = "points-on"
    """
    The repository followed holds a pointer of its own, which is not followed.
    """


@dataclass(frozen=True, kw_only=True)
class NotesRepositoryPointer:
    """
    What origin's notes branch says about where the notes live.
    """

    state: PointerState
    """
    What became of it.
    """

    repository_url: str | None = None
    """
    The URL or path it names, ``None`` where it names none or was not read.
    """

    @property
    def shown_repository_url(self) -> str | None:
        """
        :attr:`repository_url` without any credential.
        """
        if self.repository_url is None:
            return None
        return CredentialRedaction.from_environment().redacted(text=self.repository_url)

    @property
    def holds_credential(self) -> bool:
        """
        Whether :attr:`repository_url` holds a credential.
        """
        return self.shown_repository_url != self.repository_url


# %% following it


@dataclass(frozen=True, kw_only=True)
class NotesRepositoryPointerFollower:
    """
    Reads a clone's pointer and records the repository it names.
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
        """
        if self._remote_is_configured():
            return NotesRepositoryPointer(state=PointerState.OVERRIDDEN)
        branch_name = PersonalNotesSetting.BRANCH.resolve(
            project_root=self.git.working_directory, environment=self.environment
        )
        fetched = self.git.attempt(
            RemoteSubcommand.FETCH,
            GitOption.QUIET,
            GitOption.NO_WRITE_FETCH_HEAD,
            self.origin,
            f"+refs/heads/{branch_name}:"
            f"{FetchedBranchReference.NOTES_REPOSITORY_POINTER}",
        )
        if fetched.timed_out:
            return NotesRepositoryPointer(state=PointerState.ORIGIN_SILENT)
        if not fetched.succeeded:
            return NotesRepositoryPointer(state=PointerState.NOT_READ)
        pointer = self._read_fetched()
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

    def _read_fetched(self) -> NotesRepositoryPointer:
        """
        :return: The pointer on origin's notes branch as just fetched.
        """
        reference = FetchedBranchReference.NOTES_REPOSITORY_POINTER
        pointer_path = ProjectLocation.NOTES_REPOSITORY_POINTER
        if self.git.file_at(commit=reference, path=pointer_path) is None:
            return NotesRepositoryPointer(state=PointerState.NONE)
        repository_url = self.git.attempt(
            "config",
            GitOption.BLOB,
            reference.file_at(path=pointer_path),
            GitOption.GET,
            POINTER_KEY,
        ).output
        if not repository_url:
            return NotesRepositoryPointer(state=PointerState.UNREADABLE)
        return NotesRepositoryPointer(
            state=(
                PointerState.NAMES_ORIGIN
                if self._is_origin(repository_url=repository_url)
                else PointerState.FOLLOWED
            ),
            repository_url=repository_url,
        )

    def _is_origin(self, *, repository_url: str) -> bool:
        """
        :param repository_url: The URL or path the pointer names.
        :return: Whether origin is the same repository, by its URL where either names
            no ``owner/name``.
        """
        origin_url = self.git.configured_remote_url(remote=self.origin) or ""
        urls = (repository_url, origin_url)
        if not all(Repository.names_a_repository(url=url) for url in urls):
            return repository_url == origin_url
        pointed, origin = (
            Repository.from_remote_url(url=url).full_name.casefold() for url in urls
        )
        return pointed == origin

    def _record(self, *, pointer: NotesRepositoryPointer) -> None:
        """
        :param pointer: The pointer just read, recorded only where it is followed.
        """
        record = PersonalNotesSetting.REMOTE.pointer_record_file(
            project_root=self.git.working_directory
        )
        if pointer.state is not PointerState.FOLLOWED:
            record.unlink(missing_ok=True)
            return
        record.parent.mkdir(parents=True, exist_ok=True)
        TextFile(path=record).write(text=f"{pointer.repository_url}\n")
