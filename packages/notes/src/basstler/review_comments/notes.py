"""
Keeping a repository's review comments on its personal-notes branch.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any

from basstler.git.commands import GitCommandRunner
from basstler.github.client import GitHubAttemptReader
from basstler.github.repository import HasRepository, Repository
from basstler.github.repository_visibility import RepositoryVisibility
from basstler.personal_notes.access import NotesRepositoryAccess
from basstler.personal_notes.branch import (
    NotesBranchWriter,
    NotesEdit,
    NotesFileChanges,
    NotesWriteOutcome,
    PersonalNotesBranch,
    PersonalNotesLocation,
)
from basstler.review_comments.exceptions import (
    CheckoutRepositoryUnknownError,
    CommentsOutsideTheirNotesError,
    PrivateCommentsInPublicNotesError,
    UnreadableVisibilityError,
)
from basstler.review_comments.locations import ReviewCommentLocation
from basstler.review_comments.records import CollectionMark, PullRequestReviewRecord
from basstler.shell_configuration import FetchedBranchReference

# %% one write


@dataclass(frozen=True, kw_only=True)
class ReviewCommentWrite(NotesEdit):
    """
    New records of pull requests' review threads, and the time of a collection, written
    to the notes branch in one commit.
    """

    records: tuple[PullRequestReviewRecord, ...] = ()
    """
    The pull requests whose saved threads are replaced.
    """

    collected_at: datetime | None = None
    """
    When a collection listed the updated pull requests, ``None`` for a write that is no
    collection.
    """

    def apply(self, *, root: Path) -> None:
        changes: dict[PurePosixPath, str | None] = {
            ReviewCommentLocation.pull_request_record(
                number=record.pull_request.number
            ): self._document(content=record.to_json())
            for record in self.records
        }
        if self.collected_at is not None:
            changes[PurePosixPath(ReviewCommentLocation.COLLECTION.as_posix())] = (
                self._document(content=CollectionMark(self.collected_at).to_json())
            )
        NotesFileChanges(changes=changes).apply(root=root)

    @property
    def message(self) -> str:
        """
        The commit message naming the pull requests saved.
        """
        numbers = ", ".join(f"#{record.pull_request.number}" for record in self.records)
        return f"save the review comments of {numbers or 'no pull request'}"

    @staticmethod
    def _document(*, content: dict[str, Any]) -> str:
        """
        :param content: A record's saved form.
        :return: It as the text of its file.
        """
        return f"{json.dumps(content, indent=2)}\n"


# %% who may keep a repository's comments


@dataclass(frozen=True, kw_only=True)
class PrivateCommentGuard:
    """
    Which repositories' comments a notes repository may keep.
    """

    notes_repository: Repository
    """
    The repository whose personal-notes branch would keep the comments.
    """

    github: GitHubAttemptReader
    """
    Reads who can read either repository.
    """

    def ensure_may_keep(self, *, repository: Repository) -> None:
        """
        :param repository: The repository the comments were written in.
        :raises UnreadableVisibilityError: If the comments are refused because a
            visibility could not be read.
        :raises PrivateCommentsInPublicNotesError: If the notes live in another
            repository that may be public while *repository* may be private.
        """
        if repository == self.notes_repository:
            return
        visibility = RepositoryVisibility.read_from(
            github=self.github, repository=repository
        )
        if visibility is RepositoryVisibility.PUBLIC:
            return
        notes_visibility = RepositoryVisibility.read_from(
            github=self.github, repository=self.notes_repository
        )
        if notes_visibility is RepositoryVisibility.PRIVATE:
            return
        unreadable = [
            read_repository
            for read_repository, read_visibility in (
                (repository, visibility),
                (self.notes_repository, notes_visibility),
            )
            if read_visibility is RepositoryVisibility.UNREADABLE
        ]
        if unreadable:
            raise UnreadableVisibilityError(
                repository=repository,
                notes_repository=self.notes_repository,
                unreadable_repository=unreadable[0],
            )
        raise PrivateCommentsInPublicNotesError(
            repository=repository, notes_repository=self.notes_repository
        )


# %% the notes


@dataclass(frozen=True, kw_only=True)
class ReviewCommentNotes(HasRepository):
    """
    The review comments written in :attr:`repository`, kept on its personal-notes
    branch.
    """

    branch: PersonalNotesBranch
    """
    The personal-notes branch keeping them.
    """

    push_attempts: int = 3
    """
    How many times a write is applied to the latest branch and pushed before a push
    another session's writes keep rejecting is given up on.
    """

    @classmethod
    def from_clone(
        cls,
        *,
        project_root: Path,
        environment: Mapping[str, str],
        github: GitHubAttemptReader,
    ) -> ReviewCommentNotes:
        """
        :param project_root: The clone of the repository.
        :param environment: The environment the notes settings are read from.
        :param github: Reads who can read the repository and its notes repository.
        :return: The clone's own repository's comments, on its personal-notes branch.
        :raises CheckoutRepositoryUnknownError: If the clone names no GitHub repository.
        :raises PrivateCommentsInPublicNotesError: See :meth:`from_access`.
        """
        access = NotesRepositoryAccess.from_clone(
            project_root=project_root, environment=environment
        )
        if access is None:
            raise CheckoutRepositoryUnknownError()
        branch = PersonalNotesBranch(
            location=PersonalNotesLocation.resolve(
                project_root=project_root, environment=environment
            ),
            git=GitCommandRunner.build_with_network_timeout(
                working_directory=project_root
            ),
        )
        return cls.from_access(access=access, branch=branch, github=github)

    @classmethod
    def from_access(
        cls,
        *,
        access: NotesRepositoryAccess,
        branch: PersonalNotesBranch,
        github: GitHubAttemptReader,
    ) -> ReviewCommentNotes:
        """
        :param access: The clone's checkout and notes repositories.
        :param branch: The clone's personal-notes branch.
        :param github: Reads who can read either repository.
        :return: The checkout repository's comments, kept on *branch*.
        :raises CheckoutRepositoryUnknownError: If the clone names no checkout
            repository.
        :raises PrivateCommentsInPublicNotesError: See
            :meth:`PrivateCommentGuard.ensure_may_keep`.
        """
        repository = access.checkout_repository
        if repository is None:
            raise CheckoutRepositoryUnknownError()
        PrivateCommentGuard(
            notes_repository=access.notes_repository, github=github
        ).ensure_may_keep(repository=repository)
        return cls(repository=repository, branch=branch)

    def saved(self, *, number: int) -> PullRequestReviewRecord | None:
        """
        :param number: A pull request's number.
        :return: Its record on the branch as last fetched, ``None`` when it has none.
        """
        text = self.branch.git.file_at(
            commit=FetchedBranchReference.PERSONAL_NOTES,
            path=ReviewCommentLocation.pull_request_record(number=number),
        )
        if text is None:
            return None
        return PullRequestReviewRecord.from_json(data=json.loads(text), read=self)

    def last_collection(self) -> datetime | None:
        """
        :return: When a session start last collected comments, as the branch last
            fetched says, ``None`` when none has.
        """
        text = self.branch.git.file_at(
            commit=FetchedBranchReference.PERSONAL_NOTES,
            path=ReviewCommentLocation.COLLECTION,
        )
        if text is None:
            return None
        return CollectionMark.from_json(data=json.loads(text)).collected_at

    def save(self, *, write: ReviewCommentWrite) -> NotesWriteOutcome:
        """
        Push *write* to the personal-notes branch.

        :param write: The records and collection time to save.
        :return: Whether anything was pushed.
        :raises CommentsOutsideTheirNotesError: If a record is of a pull request on
            another repository.
        """
        for record in write.records:
            if record.pull_request.repository != self.repository:
                raise CommentsOutsideTheirNotesError(
                    pull_request=record.pull_request, notes_owner=self.repository
                )
        return NotesBranchWriter(
            branch=self.branch, push_attempts=self.push_attempts
        ).write(edit=write, message=write.message)
