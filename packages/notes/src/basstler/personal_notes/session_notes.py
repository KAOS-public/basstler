"""
Follow the pointer to the notes' repository and fetch the notes, at most once from each
remote, and print what session-start.sh says about them: one ``<label><TAB><value>`` row
per :class:`SessionNotesRow`.

Usage::

    "${BASSTLER_PYTHON}" -m basstler.personal_notes.session_notes \\
        --retry <command>
"""

from __future__ import annotations

import os
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Self

from cyclopts import App

from basstler.credential_redaction import CredentialRedaction
from basstler.exit_codes import StackExitCode
from basstler.git.commands import GitCommandRunner
from basstler.git.personal_notes import PersonalNotesBranch
from basstler.locations import ProjectLocation
from basstler.network_timeout import NETWORK_TIMEOUT
from basstler.personal_notes.access import NotesRepositoryAccess
from basstler.personal_notes.pointer import (
    NotesRepositoryPointer,
    NotesRepositoryPointerFollower,
    PointerState,
)
from basstler.shell_configuration import FetchedBranchReference
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

# %% the notes


class SessionNotesRow(StrEnum):
    """
    The label of a row printed for session-start.sh.
    """

    POINTER_STATE = "pointer"
    """
    The :class:`PointerState`; always printed, and first.
    """

    POINTED_REPOSITORY = "pointed"
    """
    The repository the pointer names, without any credential.
    """

    POINTER_CREDENTIAL = "credential"
    """
    Printed where the pointer holds a credential.
    """

    NOTES_REMOTE = "remote"
    """
    The remote the notes are kept on, without any credential, where it served them.
    """

    UPSTREAM_REMOTE = "upstream"
    """
    The remote of the branch's upstream, where that one served them.
    """

    SILENT_NOTES_REMOTE = "silent-remote"
    """
    The remote the notes are kept on, without any credential, where it did not answer
    within the network timeout.
    """

    OTHER_SILENT_REMOTE = "silent"
    """
    Another remote that did not answer within the network timeout.
    """

    MISSING_ACCESS = "access"
    """
    A line of how a cloud session gets the notes repository attached.
    """


@dataclass(frozen=True, kw_only=True)
class NotesSource:
    """
    What became of asking the remotes for the notes.
    """

    notes_remote: str
    """
    The remote the notes are kept on.
    """

    serving_remote: str | None
    """
    The remote they were fetched from, ``None`` where no remote has them.
    """

    silent_remotes: tuple[str, ...] = ()
    """
    The remotes that did not answer within the network timeout.
    """

    @classmethod
    def fetch(
        cls, *, branch: PersonalNotesBranch, silent_remotes: tuple[str, ...] = ()
    ) -> Self:
        """
        Fetch the branch from the first candidate that has it.

        :param branch: The notes branch.
        :param silent_remotes: Remotes already found silent, whose addresses are not
            asked again.
        :return: The remote that served it, and every silent one.
        """
        for remote in branch.candidate_remotes():
            if any(
                branch.git.remote_address(remote=silent)
                == branch.git.remote_address(remote=remote)
                for silent in silent_remotes
            ):
                continue
            fetched = branch.fetch_attempt(remote=remote)
            if fetched.succeeded:
                return cls(
                    notes_remote=branch.location.remote,
                    serving_remote=remote,
                    silent_remotes=silent_remotes,
                )
            if fetched.timed_out:
                silent_remotes = (*silent_remotes, remote)
        return cls(
            notes_remote=branch.location.remote,
            serving_remote=None,
            silent_remotes=silent_remotes,
        )

    def rows(self) -> Iterator[tuple[SessionNotesRow, str]]:
        """
        :return: The rows about the remotes asked.
        """
        redaction = CredentialRedaction.from_environment()
        if self.serving_remote is not None:
            yield (
                SessionNotesRow.NOTES_REMOTE
                if self.serving_remote == self.notes_remote
                else SessionNotesRow.UPSTREAM_REMOTE,
                redaction.redacted(text=self.serving_remote),
            )
        for remote in self.silent_remotes:
            yield (
                SessionNotesRow.SILENT_NOTES_REMOTE
                if remote == self.notes_remote
                else SessionNotesRow.OTHER_SILENT_REMOTE,
                redaction.redacted(text=remote),
            )


@dataclass(frozen=True, kw_only=True)
class SessionNotes:
    """
    The notes a session starts with.
    """

    pointer: NotesRepositoryPointer
    """
    What origin says about where they live.
    """

    source: NotesSource
    """
    Where they came from.
    """

    missing_access: str | None
    """
    How the session gets their repository attached, ``None`` where it need not.
    """

    @classmethod
    def fetch(
        cls,
        *,
        git: GitCommandRunner,
        environment: Mapping[str, str],
        retry_command: str,
    ) -> SessionNotes:
        """
        :param git: The session's clone.
        :param environment: The environment the notes settings are read from.
        :param retry_command: The command that starts the session's notes again.
        :return: The notes, fetched into :attr:`FetchedBranchReference.PERSONAL_NOTES`.
        """
        follower = NotesRepositoryPointerFollower(git=git, environment=environment)
        pointer = follower.follow()
        branch = PersonalNotesBranch.from_clone(git=git, environment=environment)
        source = cls._source(branch=branch, pointer=pointer, origin=follower.origin)
        return cls(
            pointer=pointer,
            source=source,
            missing_access=NotesRepositoryAccess.missing_in_this_session(
                project_root=git.working_directory, retry_command=retry_command
            ),
        )

    @staticmethod
    def _source(
        *, branch: PersonalNotesBranch, pointer: NotesRepositoryPointer, origin: str
    ) -> NotesSource:
        """
        Bring the notes, asking *origin* again only where the pointer's fetch failed
        for another reason than its silence.

        :param branch: The notes branch, resolved after the pointer was followed.
        :param pointer: What became of the pointer.
        :param origin: The remote whose notes branch holds the pointer.
        :return: Where the notes came from.
        """
        if pointer.state is PointerState.ORIGIN_SILENT:
            return NotesSource.fetch(branch=branch, silent_remotes=(origin,))
        if (
            pointer.state in (PointerState.OVERRIDDEN, PointerState.NOT_READ)
            or branch.location.remote != origin
        ):
            return NotesSource.fetch(branch=branch)
        branch.take(
            reference=FetchedBranchReference.NOTES_REPOSITORY_POINTER, remote=origin
        )
        return NotesSource(notes_remote=origin, serving_remote=origin)

    def rows(self) -> Iterator[tuple[SessionNotesRow, str]]:
        """
        :return: Each row's label and value, a value of several lines as one row a line.
        """
        yield SessionNotesRow.POINTER_STATE, self.pointer.state
        if self.pointer.shown_repository_address is not None:
            yield (
                SessionNotesRow.POINTED_REPOSITORY,
                self.pointer.shown_repository_address,
            )
        if self.pointer.holds_credential:
            yield (
                SessionNotesRow.POINTER_CREDENTIAL,
                ProjectLocation.NOTES_REPOSITORY_POINTER.as_posix(),
            )
        yield from self.source.rows()
        for line in (self.missing_access or "").splitlines():
            yield SessionNotesRow.MISSING_ACCESS, line


# %% the command line

app = App(help=__doc__)
"""
The command, which takes the retry command.
"""


@app.default
def fetch_session_notes(*, retry: str) -> StackExitCode:
    """
    Fetch the notes of the clone in the current directory and print their rows.

    :param retry: The command that does this again, once a repository is attached.
    :return: :attr:`StackExitCode.SUCCESS`, also when no remote has the notes: the rows
        are the answer.
    """
    notes = SessionNotes.fetch(
        # No limit on the whole fetch, however long the session waits for its notes.
        git=GitCommandRunner(
            working_directory=Path.cwd(), silence_limit=NETWORK_TIMEOUT
        ),
        environment=os.environ,
        retry_command=retry,
    )
    for label, value in notes.rows():
        logger.info(f"{label}\t{value}")
    return StackExitCode.SUCCESS


if __name__ == "__main__":
    app()
