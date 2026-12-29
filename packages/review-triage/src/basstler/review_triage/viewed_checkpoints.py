"""
The head commits the files of a pull request were last seen viewed at, kept in the clone
the triage runs in and, where that has one, on the personal-notes branch.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Annotated

from basstler.environment import GitHubActionsVariable
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.personal_notes import PersonalNotesBranch
from basstler.github.client import GitHubAttemptReader, GitHubRestClient
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.review_models import Author
from basstler.github.wire_form import CommitObjectHash
from basstler.json_model import ValidatedJSONModel
from basstler.locations import FileSuffix
from basstler.personal_notes.access import NotesRepositoryAccess
from basstler.personal_notes.branch import NotesBranchWriter, NotesEdit, NotesToSave
from basstler.personal_notes.contribution import SetupPersonalNotesSkill
from basstler.personal_notes.privacy import NotesPrivacy
from basstler.review_triage.locations import (
    ReviewTriageNotesLocation,
    ReviewTriageStateLocation,
)
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which says why checkpoints stay in the clone.
"""

# %% the file


@dataclass(frozen=True, kw_only=True)
class FilesSeenViewed:
    """
    Files of a pull request an account has viewed as they are at one head commit.
    """

    viewer: Author
    """
    The account.
    """

    head_commit: GitCommit
    """
    The pull request's head commit.
    """

    paths: frozenset[PurePosixPath]
    """
    The files.
    """


class ViewedCheckpointFile(ValidatedJSONModel):
    """
    The head commit each account was last seen to have viewed each file of one pull
    request at.
    """

    commits_by_login: dict[
        str, dict[PurePosixPath, Annotated[GitCommit, CommitObjectHash()]]
    ] = field(default_factory=dict)
    """
    The head commit by each file's path, by the login of the account.
    """

    @classmethod
    def from_text(cls, *, text: str | None) -> ViewedCheckpointFile:
        """
        :param text: The file's text, ``None`` where there is no such file.
        :return: What it records.
        """
        return cls() if text is None else cls.from_json(data=json.loads(text))

    def viewed_commits(self, *, viewer: Author) -> Mapping[PurePosixPath, GitCommit]:
        """
        :param viewer: An account.
        :return: The head commit it was last seen to have viewed each file at.
        """
        return self.commits_by_login.get(viewer.login, {})

    def text_after(self, *, seen: FilesSeenViewed) -> str:
        """
        :param seen: Files seen viewed since.
        :return: The text of the file once it records them too.
        """
        viewed_commits = {
            **self.viewed_commits(viewer=seen.viewer),
            **dict.fromkeys(seen.paths, seen.head_commit),
        }
        updated = ViewedCheckpointFile(
            commits_by_login={
                **self.commits_by_login,
                seen.viewer.login: viewed_commits,
            }
        )
        return f"{json.dumps(updated.to_json(), indent=2)}\n"


# %% where it is kept


@dataclass(frozen=True, kw_only=True)
class CheckpointsInDirectory(NotesEdit):
    """
    Adds files seen viewed to the checkpoint file in a directory, such as a checkout of
    the notes branch, keeping what others recorded there.
    """

    file_path: PurePosixPath
    """
    The checkpoint file's path in the directory.
    """

    seen: FilesSeenViewed
    """
    The files.
    """

    def apply(self, *, root: Path) -> None:
        path = root / self.file_path
        text = TextFile(path=path).read() if path.is_file() else None
        path.parent.mkdir(parents=True, exist_ok=True)
        TextFile(path=path).write(
            text=ViewedCheckpointFile.from_text(text=text).text_after(seen=self.seen)
        )


@dataclass(frozen=True, kw_only=True)
class CheckpointNotes:
    """
    The checkpoints the personal-notes branch keeps, which every clone and session of
    the viewer reads.
    """

    branch: PersonalNotesBranch
    """
    The branch, fetched.
    """

    push_attempts: int = 3
    """
    How many times a record is pushed before a push that other sessions' pushes keep
    rejecting is given up on.
    """

    @classmethod
    def reached_from(
        cls,
        *,
        git: GitCommandRunner,
        repository: Repository,
        github: GitHubAttemptReader,
    ) -> CheckpointNotes | None:
        """
        :param git: The clone the triage runs in.
        :param repository: The repository of the pull requests.
        :param github: Reads who can read it and the notes repository.
        :return: The clone's notes, ``None``, saying why, where they cannot be fetched
            or may not name the repository's files, or in an Actions run.
        """
        if GitHubActionsVariable.ACTIONS.is_true():
            return None
        branch = PersonalNotesBranch.from_clone(
            git=GitCommandRunner.build_with_network_timeout(
                working_directory=git.working_directory
            ),
            environment=os.environ,
        )
        fetch = NotesToSave(branch=branch).attempt_fetch()
        if fetch.refusal is not None:
            logger.warning(
                "Keeping the files seen viewed in this clone only: "
                f"{fetch.refusal.error_message()}. Run "
                f"/{SetupPersonalNotesSkill.skill_name} to keep them for every clone "
                "and session"
            )
            return None
        access = NotesRepositoryAccess.from_clone(
            project_root=git.working_directory, environment=os.environ
        )
        if access is None or not NotesPrivacy(
            notes_repository=access.notes_repository, github=github
        ).may_keep(repository=repository):
            logger.warning(
                "Keeping the files seen viewed in this clone only, as people who cannot "
                f"read {repository.full_name} may be able to read the personal notes"
            )
            return None
        return cls(branch=branch)

    def read(self, *, file_path: PurePosixPath) -> ViewedCheckpointFile:
        """
        :param file_path: A pull request's checkpoint file.
        :return: What the branch as last fetched records of it.
        """
        return ViewedCheckpointFile.from_text(
            text=self.branch.text_of(
                path=ReviewTriageNotesLocation.VIEWED_CHECKPOINTS / file_path
            )
        )

    def record(self, *, file_path: PurePosixPath, seen: FilesSeenViewed) -> None:
        """
        Push the files seen viewed.

        :param file_path: The pull request's checkpoint file.
        :param seen: The files.
        :raises NotesRepositoryNotSavedToError: If the notes can no longer be reached.
        :raises NotesPushFailedError: If the push fails.
        """
        directory = PurePosixPath(
            ReviewTriageNotesLocation.VIEWED_CHECKPOINTS.as_posix()
        )
        NotesBranchWriter(branch=self.branch, push_attempts=self.push_attempts).write(
            edit=CheckpointsInDirectory(file_path=directory / file_path, seen=seen),
            message=f"Record the files seen viewed in {file_path.with_suffix('').as_posix()}",
        )


# %% reading and recording


@dataclass(frozen=True, kw_only=True)
class ViewedCheckpoints:
    """
    The heads one pull request's files were last seen viewed at, for each account.
    """

    file_path: PurePosixPath
    """
    The path of the file keeping them, in :attr:`clone_directory` and in the notes'
    directory.
    """

    clone_directory: Path
    """
    The directory of the clone keeping such files, shared by its worktrees.
    """

    notes: CheckpointNotes | None = None
    """
    The notes keeping them too, ``None`` for the clone alone.
    """

    @classmethod
    def from_clone(
        cls,
        *,
        git: GitCommandRunner,
        pull_request: PullRequestReference,
        github: GitHubAttemptReader | None = None,
    ) -> ViewedCheckpoints:
        """
        :param git: The clone the triage runs in.
        :param pull_request: The pull request.
        :param github: Reads who can read the repository and its notes repository, as
            the logged-in account when ``None``.
        :return: The checkpoints the clone and its personal notes keep of it.
        """
        repository = pull_request.repository
        return cls(
            file_path=PurePosixPath(
                repository.owner,
                repository.name,
                f"{pull_request.number}{FileSuffix.JSON}",
            ),
            clone_directory=git.repository_state_path(
                location=ReviewTriageStateLocation.VIEWED_CHECKPOINTS
            ),
            notes=CheckpointNotes.reached_from(
                git=git, repository=repository, github=github or GitHubRestClient()
            ),
        )

    def viewed_commits(self, *, viewer: Author) -> Mapping[PurePosixPath, GitCommit]:
        """
        :param viewer: An account.
        :return: A head commit the account was seen to have viewed each file at, by the
            file's path, the one in the notes where both keep one.
        """
        path = self.clone_directory / self.file_path
        in_clone = ViewedCheckpointFile.from_text(
            text=TextFile(path=path).read() if path.is_file() else None
        ).viewed_commits(viewer=viewer)
        if self.notes is None:
            return in_clone
        in_notes = self.notes.read(file_path=self.file_path)
        return {**in_clone, **in_notes.viewed_commits(viewer=viewer)}

    def record(
        self, *, viewer: Author, head_commit: GitCommit, paths: frozenset[PurePosixPath]
    ) -> None:
        """
        :param viewer: An account.
        :param head_commit: The pull request's head commit.
        :param paths: The files the account has viewed at it.
        """
        if not paths:
            return
        seen = FilesSeenViewed(viewer=viewer, head_commit=head_commit, paths=paths)
        CheckpointsInDirectory(file_path=self.file_path, seen=seen).apply(
            root=self.clone_directory
        )
        if self.notes is not None:
            self.notes.record(file_path=self.file_path, seen=seen)
