"""
The failures of writing the personal-notes branch.
"""

from __future__ import annotations

from abc import ABC
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from krrood.exceptions import DataclassException

from basstler.credential_redaction import CredentialRedaction
from basstler.git.commit import GitCommit
from basstler.locations import PluginLocation, ProjectLocation
from basstler.shell_configuration import PersonalNotesSetting

# %% the personal-notes branch


@dataclass(kw_only=True)
class NotesRepositoryNotSavedToError(DataclassException, RuntimeError, ABC):
    """
    Raised when the notes are kept in a repository a save did not reach, so nothing was
    saved.
    """

    remote: str
    """
    The remote or URL naming the notes repository, which a message shows only through
    :class:`~basstler.credential_redaction.CredentialRedaction`.
    """

    def suggest_correction(self) -> str:
        return (
            f"run {PluginLocation.SESSION_START_SCRIPT.path_under_exported_root}, which "
            f"reads the notes from there or says how to reach it, then run this command again"
        )


@dataclass(kw_only=True)
class NotesRepositoryNotReachedError(NotesRepositoryNotSavedToError):
    """
    Raised when git cannot read the repository named for the notes.
    """

    def error_message(self) -> str:
        return CredentialRedaction.from_environment().redacted(
            text=(
                f"nothing was written: the notes repository '{self.remote}' cannot be "
                f"reached, and notes are saved nowhere else"
            )
        )


@dataclass(kw_only=True)
class NotesNotStoredError(NotesRepositoryNotSavedToError):
    """
    Raised when the notes repository answers, but the clone does not store the notes it
    fetches from there.
    """

    git_directory: Path
    """
    The clone's git directory, where they would be stored.
    """

    def error_message(self) -> str:
        return CredentialRedaction.from_environment().redacted(
            text=(
                f"nothing was written: '{self.remote}' has the notes branch, but this "
                f"clone could not store it in '{self.git_directory.as_posix()}'"
            )
        )

    def suggest_correction(self) -> str:
        """
        Unlike :meth:`NotesRepositoryNotSavedToError.suggest_correction`, for a git
        directory that does not take what is fetched.
        """
        return (
            "make that directory writable, with space left, then run this command again"
        )


@dataclass(kw_only=True)
class PointerNotFollowedError(NotesRepositoryNotSavedToError):
    """
    Raised when the project's own notes branch points to the notes repository, and no
    session start followed the pointer yet.
    """

    def error_message(self) -> str:
        return CredentialRedaction.from_environment().redacted(
            text=(
                f"nothing was written: the notes are kept in '{self.remote}', which the "
                f"pointer on this repository's notes branch names and this clone does not "
                f"follow yet"
            )
        )

    def suggest_correction(self) -> str:
        """
        Unlike :meth:`NotesRepositoryNotSavedToError.suggest_correction`, for a clone
        that does not follow the pointer yet.
        """
        return CredentialRedaction.from_environment().redacted(
            text=(
                f"run 'git config {PersonalNotesSetting.REMOTE.git_config_key} "
                f"{self.remote}', then run this command again"
            )
        )


@dataclass(kw_only=True)
class PointerToNoOtherRepositoryError(NotesRepositoryNotSavedToError):
    """
    Raised when the notes branch of :attr:`remote` holds a pointer that names no other
    repository, so where the notes are kept is not known.
    """

    def error_message(self) -> str:
        return CredentialRedaction.from_environment().redacted(
            text=(
                f"nothing was written: the pointer "
                f"'{ProjectLocation.NOTES_REPOSITORY_POINTER.as_posix()}' on "
                f"'{self.remote}' names no repository under the key this package "
                f"reads, or that same repository at another address"
            )
        )

    def suggest_correction(self) -> str:
        """
        Unlike :meth:`NotesRepositoryNotSavedToError.suggest_correction`, for a pointer
        no session start can follow.
        """
        return "correct the pointer or remove it, then run this command again"


@dataclass(kw_only=True)
class NotesPushFailedError(DataclassException, RuntimeError, ABC):
    """
    Raised when git reports a push of a write to the personal-notes branch as failed.
    """

    branch: str
    """
    The personal-notes branch pushed to.
    """


@dataclass(kw_only=True)
class NotesPushUnconfirmedError(NotesPushFailedError):
    """
    Raised when it cannot be checked after such a push whether it arrived all the same.
    """

    remote: str
    """
    The remote or URL pushed to, which a message shows only through
    :class:`~basstler.credential_redaction.CredentialRedaction`.
    """

    commit: GitCommit
    """
    The commit pushed.
    """

    def error_message(self) -> str:
        return CredentialRedaction.from_environment().redacted(
            text=(
                f"it is not known whether the change was saved: git reported the push to "
                f"'{self.branch}' on '{self.remote}' as failed, and it could not be "
                f"checked whether it arrived"
            )
        )

    def suggest_correction(self) -> str:
        return CredentialRedaction.from_environment().redacted(
            text=(
                f"once 'git fetch {self.remote} {self.branch}' works, look for commit "
                f"{self.commit} in 'git log FETCH_HEAD': if it is there, the change was "
                f"saved; if not, run this command again"
            )
        )


@dataclass(kw_only=True)
class NotesPushRejectedError(NotesPushFailedError):
    """
    Raised when the remote rejected every push of a write to the personal-notes branch.
    """

    attempts: int
    """
    How many pushes were made.
    """

    push_error_output: str
    """
    What git printed refusing the last push.
    """

    def error_message(self) -> str:
        return (
            f"every one of {self.attempts} pushes to '{self.branch}' was rejected; "
            f"git printed:\n{self.push_error_output}"
        )

    def suggest_correction(self) -> str:
        return "check that this credential may push to the branch, then run it again"


@dataclass(kw_only=True)
class UnsafeNotesPathError(DataclassException, ValueError):
    """
    Raised when a path to write on the personal-notes branch could leave it.
    """

    path: PurePosixPath
    """
    The refused path.
    """

    def error_message(self) -> str:
        return f"{self.path} would be written outside the personal-notes branch's root"

    def suggest_correction(self) -> str:
        return "give a path relative to the branch's root, with no '..' component"
