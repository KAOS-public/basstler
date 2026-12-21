"""
The model-scale settings a personal-notes branch holds: the branch's default and each
person's own.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Self

from basstler.class_property import classproperty
from basstler.github.client import GitHubAttemptClient
from basstler.locations import ProjectLocation
from basstler.personal_notes.git_identity import GitIdentityRecord
from basstler.personal_notes.branch import (
    NotesBranchWriter,
    NotesFileChanges,
    NotesWriteOutcome,
)
from basstler.plan.model_scale import ModelScaleSetting
from basstler.plan.notes_document import NotesDocumentStore


@dataclass(frozen=True, kw_only=True)
class ModelScaleStore(NotesDocumentStore[ModelScaleSetting]):
    """
    Reads and writes the model-scale setting every person on a notes branch reads until
    they pick their own.
    """

    @classproperty
    def document_path(cls) -> PurePosixPath:
        return PurePosixPath(ProjectLocation.MODEL_SCALE)

    @classmethod
    def from_session(cls, *, project_root: Path, client: GitHubAttemptClient) -> Self:
        """
        :param project_root: The clone whose settings say where the notes are.
        :param client: Asks GitHub whose credential the session holds.
        :return: The store of the account the session works as; the branch's default
            store when GitHub does not say who that is.
        """
        record = GitIdentityRecord.from_session(
            project_root=project_root, environment=os.environ, client=client
        )
        branch = cls.from_project_root(project_root=project_root).branch
        if record.login is None:
            return cls(branch=branch)
        return PersonalModelScaleStore(
            branch=branch, login=record.login, owns_notes_branch=record.is_owner
        )

    def read_in_force(self) -> ModelScaleSetting:
        """
        Fetch the notes branch, then read this store's setting.

        :raises NotesBranchMissingError: If no remote has the notes branch.
        :return: The setting this store holds; the branch's default when it holds none.
        """
        self.branch.fetch()
        if self.has_fetched_document():
            return self.read_fetched()
        return ModelScaleStore(branch=self.branch).read_fetched()


@dataclass(frozen=True, kw_only=True)
class PersonalModelScaleStore(ModelScaleStore):
    """
    Reads and writes the model-scale setting one person picked on a notes branch shared
    with others.
    """

    login: str
    """
    The GitHub login of the person the setting belongs to.
    """

    owns_notes_branch: bool
    """
    Whether the person owns the notes branch's repository, so their pick is also the
    branch's default.
    """

    @property
    def document_path(self) -> PurePosixPath:
        """
        :attr:`ModelScaleStore.document_path`: the scale file of :attr:`login`.
        """
        return PurePosixPath(
            ProjectLocation.PERSONAL_MODEL_SCALES
        ) / ModelScaleSetting.personal_file_name(login=self.login)

    def write(self, *, document: ModelScaleSetting, message: str) -> NotesWriteOutcome:
        """
        See :meth:`NotesDocumentStore.write`.

        The setting of the notes branch's owner is also written as the branch's default.
        """
        changes = {self.document_path: document.render()}
        if self.owns_notes_branch:
            changes[ModelScaleStore.document_path] = document.render()
        return NotesBranchWriter(branch=self.branch).write(
            edit=NotesFileChanges(changes=changes), message=message
        )
