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
from basstler.plan.exceptions import ModelScaleLoginUnknownError
from basstler.plan.model_scale import ModelScaleSetting
from basstler.plan.notes_document import NotesDocumentStore


@dataclass(frozen=True)
class ModelScaleStore(NotesDocumentStore[ModelScaleSetting]):
    """
    Reads and writes the model-scale setting every person on a notes branch reads until
    they pick their own.
    """

    @classproperty
    def document_path(cls) -> PurePosixPath:
        return PurePosixPath(ProjectLocation.MODEL_SCALE)


@dataclass(frozen=True)
class PersonalModelScaleStore(NotesDocumentStore[ModelScaleSetting]):
    """
    Reads and writes the model-scale setting one person picked on a notes branch shared
    with others.
    """

    login: str
    """
    The GitHub login of the person the setting belongs to.
    """

    @property
    def document_path(self) -> PurePosixPath:
        return (
            PurePosixPath(ProjectLocation.PERSONAL_MODEL_SCALES) / f"{self.login}.yaml"
        )

    @classmethod
    def from_session(cls, project_root: Path, client: GitHubAttemptClient) -> Self:
        """
        :param project_root: The clone whose settings say where the notes are.
        :param client: Asks GitHub whose credential the session holds.
        :raises ModelScaleLoginUnknownError: If GitHub does not say who that is.
        :return: The store of the account the session works as.
        """
        login = GitIdentityRecord.of_session(
            project_root=project_root, environment=os.environ, client=client
        ).login
        if login is None:
            raise ModelScaleLoginUnknownError()
        return cls(ModelScaleStore.from_project_root(project_root).branch, login)

    def read_in_force(self) -> ModelScaleSetting:
        """
        Fetch the notes branch, then read the person's own setting.

        :raises NotesBranchMissingError: If no remote has the notes branch.
        :return: The person's own setting; the branch's default when they picked none.
        """
        self.branch.fetch()
        if self.has_fetched_document():
            return self.read_fetched()
        return ModelScaleStore(self.branch).read_fetched()
