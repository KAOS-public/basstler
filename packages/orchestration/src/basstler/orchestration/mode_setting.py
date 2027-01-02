"""
The orchestration mode each repository has set on a notes branch.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Annotated

import pydantic

from basstler.class_property import classproperty
from basstler.github.client import GitHubAttemptClient
from basstler.github.repository import Repository
from basstler.github.repository_details import RepositoryDetailsRead
from basstler.locations import ClaudeCodeVariable
from basstler.orchestration.mode import OrchestrationMode
from basstler.orchestration.locations import OrchestrationProjectLocation
from basstler.orchestration.exceptions import (
    ModeChangeRefusal,
    ModeLooserThanSetting,
    ModeReservedToOwner,
)
from basstler.personal_notes.branch import NotesWriteOutcome
from basstler.personal_notes.git_identity import GitIdentityRecord
from basstler.plan.notes_document import NotesDocument, NotesDocumentStore
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which reports a setting that was not checked.
"""

# %% the setting


def repository_from_key(key: Repository | str) -> Repository:
    """
    :param key: A repository, or its ``owner/name`` as the setting's file writes it.
    :return: The repository.
    :raises MalformedRepositoryError: If *key* is text that is not ``owner/name``.
    """
    return Repository.parse(text=key) if isinstance(key, str) else key


RepositoryFullName = Annotated[
    Repository,
    pydantic.PlainValidator(repository_from_key),
    pydantic.PlainSerializer(str),
]
"""
A repository, written in the setting as ``owner/name``.
"""


class OrchestrationModeSetting(NotesDocument):
    """
    The mode each repository's orchestrations run in, as a notes branch holds it.
    """

    modes: dict[RepositoryFullName, OrchestrationMode] = pydantic.Field(
        default_factory=dict
    )
    """
    Each repository's mode; a repository not listed runs in production.
    """

    def mode_of(self, *, repository: Repository) -> OrchestrationMode:
        """
        :param repository: The repository whose orchestrations are meant.
        :return: Its mode; :attr:`OrchestrationMode.PRODUCTION` when it is not listed.
        """
        return self.modes.get(repository, OrchestrationMode.PRODUCTION)

    def copy_with_repository_mode(
        self, *, repository: Repository, mode: OrchestrationMode
    ) -> OrchestrationModeSetting:
        """
        :param repository: The repository whose mode is set.
        :param mode: Its new mode.
        :return: This setting with *repository* in *mode* and every other unchanged.
        """
        return OrchestrationModeSetting(modes={**self.modes, repository: mode})


class ModeSettingNotice(StrEnum):
    """
    What a reader of the setting is told beside the mode it got.
    """

    NOT_CHECKED = (
        "The repository's orchestration mode was not checked: its notes branch could not"
        " be fetched, because no remote has it or one could not be read. Production"
        " applies."
    )
    """
    The notes branch could not be fetched, so the stricter mode applies.
    """


# %% who sets a mode


@dataclass(frozen=True, kw_only=True)
class ModeSetter:
    """
    The session setting a repository's mode: the GitHub account it works as, and where
    it runs.

    .. warning:: The account identifies whose credential the session holds, not the
        person: every session holding the owner's credential works as the owner.
    """

    identity: GitIdentityRecord
    """
    The account the session works as, beside the notes repository.
    """

    administers_notes_repository: bool
    """
    Whether GitHub reports the account as an admin of the notes repository.
    """

    in_cloud_session: bool
    """
    Whether the session is a Claude Code cloud session.
    """

    @classmethod
    def from_session(
        cls, *, project_root: Path, client: GitHubAttemptClient
    ) -> ModeSetter:
        """
        :param project_root: The clone whose notes settings are read.
        :param client: Asks GitHub whose credential the session holds.
        :return: The session this process runs in.
        """
        identity = GitIdentityRecord.from_session(
            project_root=project_root, environment=os.environ, client=client
        )
        notes_details = (
            None
            if identity.notes_repository is None
            else RepositoryDetailsRead(repository=identity.notes_repository)
            .attempt(client=client)
            .resource
        )
        return cls(
            identity=identity,
            administers_notes_repository=notes_details is not None
            and notes_details.account_role.is_admin,
            in_cloud_session=ClaudeCodeVariable.REMOTE.is_true(),
        )

    def refusal(self, *, mode: OrchestrationMode) -> ModeChangeRefusal | None:
        """
        :param mode: The mode to set.
        :return: Why this session may not set *mode*, ``None`` when it may.
        """
        if not mode.is_reserved_to_owner:
            return None
        if self.in_cloud_session:
            return ModeChangeRefusal.CLOUD_SESSION
        if self.identity.is_confirmed_owner or self.administers_notes_repository:
            return None
        return ModeChangeRefusal.NOT_THE_OWNER


# %% the store


@dataclass(frozen=True, kw_only=True)
class OrchestrationModeStore(NotesDocumentStore[OrchestrationModeSetting]):
    """
    Reads and writes each repository's orchestration mode on a notes branch.
    """

    @classproperty
    def document_path(cls) -> PurePosixPath:
        return PurePosixPath(OrchestrationProjectLocation.MODE_SETTING)

    def mode_in_force(self, *, repository: Repository) -> OrchestrationMode:
        """
        Fetch the notes branch, then read *repository*'s mode.

        :return: The mode the notes branch holds for *repository*;
            :attr:`OrchestrationMode.PRODUCTION` when it holds none, or when the branch
            cannot be fetched, which is reported.
        """
        if self.branch.fetch_if_present() is None:
            logger.warning(ModeSettingNotice.NOT_CHECKED)
            return OrchestrationMode.PRODUCTION
        return self.read_fetched().mode_of(repository=repository)

    def delegated_mode(
        self, *, repository: Repository, option: OrchestrationMode | None
    ) -> OrchestrationMode:
        """
        :param repository: The repository the delegation is for.
        :param option: The mode the command was given, ``None`` when none.
        :raises ModeLooserThanSetting: If *option* is looser than *repository*'s mode.
        :return: *option* when given, else *repository*'s mode in force.
        """
        setting = self.mode_in_force(repository=repository)
        if option is None:
            return setting
        if option.is_looser_than(other=setting):
            raise ModeLooserThanSetting(
                mode=option, setting=setting, repository=repository
            )
        return option

    def write_mode(
        self,
        *,
        repository: Repository,
        mode: OrchestrationMode,
        setter: ModeSetter,
    ) -> NotesWriteOutcome:
        """
        Set *repository*'s mode on the notes branch, keeping every other repository's,
        and push it.

        :param setter: The session setting the mode.
        :raises ModeReservedToOwner: If *setter* may not set *mode*.
        :raises NotesBranchMissingError: If no remote the notes may be saved to has the
            notes branch.
        :raises NotesRepositoryNotSavedToError: If the repository the notes are kept in
            cannot be read.
        :return: Whether anything was pushed.
        """
        refusal = setter.refusal(mode=mode)
        if refusal is not None:
            raise ModeReservedToOwner(
                mode=mode,
                repository=repository,
                notes_repository=setter.identity.notes_repository,
                login=setter.identity.login,
                reason=refusal,
            )
        return self.update(
            change=lambda setting: setting.copy_with_repository_mode(
                repository=repository, mode=mode
            ),
            message=f"Set the orchestration mode of {repository} to {mode}",
        )
