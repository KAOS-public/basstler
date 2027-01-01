"""
The failures of keeping review comments in the personal notes.
"""

from __future__ import annotations

from dataclasses import dataclass

from krrood.exceptions import DataclassException

from basstler.class_property import classproperty
from basstler.exit_codes import CommandFailure, StackExitCode
from basstler.github.repository import PullRequestReference, Repository

# %% the notes a comment may reach


@dataclass(kw_only=True)
class CommentsOutsideTheirNotesError(CommandFailure, DataclassException, ValueError):
    """
    Raised when a pull request's comments would be saved in another repository's notes.
    """

    @classproperty
    def exit_code(cls) -> StackExitCode:
        """:return: The status this kind of error ends a command with."""
        return StackExitCode.MOVE_REFUSED

    pull_request: PullRequestReference
    """
    The pull request the comments were written on.
    """
    notes_owner: Repository
    """
    The repository whose notes were asked to keep them.
    """

    def error_message(self) -> str:
        return (
            f"The review comments of {self.pull_request.url} belong in the notes of "
            f"{self.pull_request.repository.full_name}, not of "
            f"{self.notes_owner.full_name}."
        )

    def suggest_correction(self) -> str:
        return (
            f"Save them from a clone of {self.pull_request.repository.full_name}, whose "
            "notes keep its comments."
        )


@dataclass(kw_only=True)
class PrivateCommentsInPublicNotesError(CommandFailure, DataclassException, ValueError):
    """
    Raised when a repository that may be private keeps its notes in one that may be
    public.
    """

    @classproperty
    def exit_code(cls) -> StackExitCode:
        """:return: The status this kind of error ends a command with."""
        return StackExitCode.MOVE_REFUSED

    repository: Repository
    """
    The repository the comments were written in.
    """
    notes_repository: Repository
    """
    The repository its personal-notes branch lives in.
    """

    def error_message(self) -> str:
        return (
            f"The review comments of {self.repository.full_name} may not be kept in "
            f"the notes of {self.notes_repository.full_name}: the first is not known "
            "to be public, and the second is not known to be private."
        )

    def suggest_correction(self) -> str:
        return (
            f"Keep the notes of {self.repository.full_name} in a private repository, or "
            "in the repository itself."
        )


@dataclass(kw_only=True)
class UnreadableVisibilityError(PrivateCommentsInPublicNotesError):
    """
    Raised when the comments are refused because a repository's visibility could not be
    read.
    """

    unreadable_repository: Repository
    """
    The repository whose visibility GitHub refused to say or could not be asked for.
    """

    def error_message(self) -> str:
        """
        Names the unreadable repository, unlike the :meth:`overridden one
        <PrivateCommentsInPublicNotesError.error_message>`.
        """
        return (
            f"The review comments of {self.repository.full_name} may not be kept in "
            f"the notes of {self.notes_repository.full_name}: the visibility of "
            f"{self.unreadable_repository.full_name} could not be read."
        )

    def suggest_correction(self) -> str:
        """
        Asks for read access, unlike the :meth:`overridden one
        <PrivateCommentsInPublicNotesError.suggest_correction>`.
        """
        return (
            "Check that GitHub is reachable and that the token can read "
            f"{self.unreadable_repository.full_name}."
        )


@dataclass(kw_only=True)
class CheckoutRepositoryUnknownError(CommandFailure, DataclassException, LookupError):
    """
    Raised when the clone's remotes name no GitHub repository whose comments to keep.
    """

    @classproperty
    def exit_code(cls) -> StackExitCode:
        """:return: The status this kind of error ends a command with."""
        return StackExitCode.REMOTES_UNRESOLVED

    def error_message(self) -> str:
        return (
            "Neither the clone's origin nor its personal-notes remote names a GitHub "
            "repository, so there are no review comments to keep."
        )

    def suggest_correction(self) -> str:
        return "Run this from a clone of a GitHub repository."
