"""
The setup checks of where the personal notes are kept, which read only the clone's
settings.
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from dataclasses import dataclass

from basstler.class_property import classproperty
from basstler.credential_redaction import CredentialRedaction
from basstler.git.commands import GitCommandRunner
from basstler.git.remote import Remote
from basstler.personal_notes.branch import PersonalNotesLocation
from basstler.setup.checks import SetupCheck
from basstler.setup.report import (
    CheckResult,
    CheckStatus,
    InspectedClone,
    SetupCheckName,
)
from basstler.shell_configuration import (
    PersonalNotesSetting,
    PersonalNotesSettingSource,
    ResolvedPersonalNotesSetting,
)

# %% where the notes are kept


@dataclass(frozen=True, kw_only=True)
class NotesSettingCheck(SetupCheck, ABC):
    """
    What one setting of where the notes are kept is, and what named it: context for the
    checks after it.
    """

    @classproperty
    @abstractmethod
    def setting(cls) -> PersonalNotesSetting:
        """
        The setting.
        """

    def result(self, *, clone: InspectedClone) -> CheckResult:
        resolved = self.setting.resolve_with_source(
            project_root=clone.project_root, environment=os.environ
        )
        shown_value = CredentialRedaction.from_environment().redacted(
            text=resolved.value
        )
        return CheckResult(
            status=CheckStatus.INFORMATIONAL,
            detail=f"{shown_value} (from {self.origin_of(resolved=resolved, clone=clone)})",
        )

    def origin_of(
        self, *, resolved: ResolvedPersonalNotesSetting, clone: InspectedClone
    ) -> str:
        """
        :param resolved: The setting's value, and the kind of source that named it.
        :param clone: The clone it is in force in.
        :return: That source by name.
        """
        match resolved.source:
            case PersonalNotesSettingSource.GIT_CONFIGURATION:
                return f"{resolved.source} {self.setting.git_config_key}"
            case PersonalNotesSettingSource.ENVIRONMENT_VARIABLE:
                return f"{resolved.source} {self.setting.environment_variable}"
            case PersonalNotesSettingSource.RECORDED_POINTER:
                branch_name = PersonalNotesSetting.BRANCH.resolve(
                    project_root=clone.project_root, environment=os.environ
                )
                return f"the pointer on origin's {branch_name}"
            case PersonalNotesSettingSource.DEFAULT:
                return resolved.source


@dataclass(frozen=True, kw_only=True)
class NotesRemoteCheck(NotesSettingCheck):
    """
    The remote the notes branch is on.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.NOTES_REMOTE

    @classproperty
    def setting(cls) -> PersonalNotesSetting:
        return PersonalNotesSetting.REMOTE


@dataclass(frozen=True, kw_only=True)
class NotesBranchNameCheck(NotesSettingCheck):
    """
    The notes branch's name.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.NOTES_BRANCH_NAME

    @classproperty
    def setting(cls) -> PersonalNotesSetting:
        return PersonalNotesSetting.BRANCH


@dataclass(frozen=True, kw_only=True)
class NotesPathCheck(NotesSettingCheck):
    """
    The notes file's path on the notes branch.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.NOTES_PATH

    @classproperty
    def setting(cls) -> PersonalNotesSetting:
        return PersonalNotesSetting.PATH


@dataclass(frozen=True, kw_only=True)
class NotesRemoteUrlCheck(SetupCheck):
    """
    The URL of the remote the notes branch is on, which says whose repository it is.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.NOTES_REMOTE_URL

    def result(self, *, clone: InspectedClone) -> CheckResult:
        location = PersonalNotesLocation.resolve(
            project_root=clone.project_root, environment=os.environ
        )
        remote = Remote(
            git=GitCommandRunner(working_directory=clone.project_root),
            location=location.remote,
        )
        return CheckResult(
            status=CheckStatus.INFORMATIONAL,
            detail=CredentialRedaction.from_environment().redacted(text=remote.url),
        )
