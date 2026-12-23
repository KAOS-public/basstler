"""
Follow the pointer to the notes' repository and fetch the notes, at most once from each
remote, and print what session-start.sh says about them: one ``<label><TAB><value>`` row
per :class:`SessionNotesRow`.

Usage:
    "${BASSTLER_PYTHON}" -m basstler.personal_notes.session_notes --retry <command>
"""

from __future__ import annotations

import os
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path

from cyclopts import App

from basstler.credential_redaction import CredentialRedaction
from basstler.exit_codes import StackExitCode
from basstler.git.commands import GitCommandRunner
from basstler.locations import ProjectLocation
from basstler.personal_notes.access import NotesRepositoryAccess
from basstler.personal_notes.branch import PersonalNotesBranch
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

    SERVING_REMOTE = "remote"
    """
    The remote the notes came from, without any credential; absent where none has them.
    """

    MISSING_ACCESS = "access"
    """
    A line of how a cloud session gets the notes repository attached.
    """


@dataclass(frozen=True, kw_only=True)
class SessionNotes:
    """
    The notes a session starts with.
    """

    pointer: NotesRepositoryPointer
    """
    What origin says about where they live.
    """

    serving_remote: str | None
    """
    The remote they were fetched from, ``None`` where no remote has them.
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
        serving_remote = cls._serving_remote(
            branch=branch, pointer=pointer, origin=follower.origin
        )
        if (
            serving_remote is not None
            and pointer.state is PointerState.FOLLOWED
            and branch.text_of(path=ProjectLocation.NOTES_REPOSITORY_POINTER)
            is not None
        ):
            pointer = replace(pointer, state=PointerState.POINTS_ON)
        return cls(
            pointer=pointer,
            serving_remote=serving_remote,
            missing_access=NotesRepositoryAccess.missing_in_this_session(
                project_root=git.working_directory, retry_command=retry_command
            ),
        )

    @staticmethod
    def _serving_remote(
        *, branch: PersonalNotesBranch, pointer: NotesRepositoryPointer, origin: str
    ) -> str | None:
        """
        Bring the notes, without asking *origin* again for what the pointer's fetch
        already answered.

        :param branch: The notes branch, resolved after the pointer was followed.
        :param pointer: What became of the pointer.
        :param origin: The remote whose notes branch holds the pointer.
        :return: The remote the notes came from, ``None`` where no remote has them.
        """
        if pointer.state is PointerState.NOT_READ:
            return branch.fetch_if_present(unavailable_remotes=(origin,))
        if pointer.state is PointerState.OVERRIDDEN or branch.location.remote != origin:
            return branch.fetch_if_present()
        branch.take(
            reference=FetchedBranchReference.NOTES_REPOSITORY_POINTER, remote=origin
        )
        return origin

    def rows(self) -> Iterator[tuple[SessionNotesRow, str]]:
        """
        :return: Each row's label and value, a value of several lines as one row a line.
        """
        yield SessionNotesRow.POINTER_STATE, self.pointer.state
        if self.pointer.shown_repository_url is not None:
            yield (
                SessionNotesRow.POINTED_REPOSITORY,
                self.pointer.shown_repository_url,
            )
        if self.pointer.holds_credential:
            yield (
                SessionNotesRow.POINTER_CREDENTIAL,
                ProjectLocation.NOTES_REPOSITORY_POINTER.as_posix(),
            )
        if self.serving_remote is not None:
            yield (
                SessionNotesRow.SERVING_REMOTE,
                CredentialRedaction.from_environment().redacted(
                    text=self.serving_remote
                ),
            )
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
        git=GitCommandRunner.build_with_network_timeout(working_directory=Path.cwd()),
        environment=os.environ,
        retry_command=retry,
    )
    for label, value in notes.rows():
        logger.info(f"{label}\t{value}")
    return StackExitCode.SUCCESS


if __name__ == "__main__":
    app()
