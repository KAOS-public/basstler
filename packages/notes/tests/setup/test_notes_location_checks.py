"""
Tests for :mod:`basstler.setup.notes_location_checks`: where the notes are kept, and
what named each setting.
"""

from __future__ import annotations

import pytest

from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.locations import RepositoryStateLocation
from basstler.plugin_root import PluginRoot
from basstler.setup.checks import SetupCheck
from basstler.setup.notes_location_checks import (
    NotesBranchNameCheck,
    NotesPathCheck,
    NotesRemoteCheck,
    NotesRemoteUrlCheck,
)
from basstler.setup.report import CheckResult, CheckStatus, InspectedClone
from basstler.shell_configuration import PersonalNotesSetting
from basstler.text_file import TextFile

from basstler_testing.constants.stack import RemoteName
from basstler_testing.scratch_repository import ScratchRepository


@pytest.fixture
def notes_repository(
    scratch_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> ScratchRepository:
    """
    :return: A scratch repository with no setting of where its notes are kept.
    """
    for setting in PersonalNotesSetting:
        monkeypatch.delenv(setting.environment_variable, raising=False)
    return scratch_repository


def clone_of(repository: ScratchRepository) -> InspectedClone:
    """
    :param repository: The repository to check.
    :return: The repository as the checks take it.
    """
    return InspectedClone(
        project_root=repository.project_root,
        plugin_root=PluginRoot(directory=repository.plugin_root),
    )


# %% where the notes are kept


@pytest.mark.parametrize(
    ("check", "setting"),
    [
        (NotesRemoteCheck(), PersonalNotesSetting.REMOTE),
        (NotesBranchNameCheck(), PersonalNotesSetting.BRANCH),
        (NotesPathCheck(), PersonalNotesSetting.PATH),
    ],
)
def test_a_setting_is_said_with_what_named_it(
    check: SetupCheck,
    setting: PersonalNotesSetting,
    notes_repository: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    The default, then the environment over it, then git config over both.
    """
    clone = clone_of(notes_repository)
    details = [check.result(clone=clone).detail]
    monkeypatch.setenv(setting.environment_variable, "from-environment")
    details.append(check.result(clone=clone).detail)
    notes_repository.run_git(
        GitSubcommand.CONFIGURATION, setting.git_config_key, "from-configuration"
    )
    details.append(check.result(clone=clone).detail)

    assert details == [
        f"{setting.default} (from built-in default)",
        f"from-environment (from environment variable {setting.environment_variable})",
        f"from-configuration (from git config {setting.git_config_key})",
    ]


def test_a_remote_origin_s_pointer_named_says_so(notes_repository: ScratchRepository):
    """
    Session start recorded the pointer, on the branch the clone's notes are named.
    """
    notes_repository.run_git(
        GitSubcommand.CONFIGURATION,
        PersonalNotesSetting.BRANCH.git_config_key,
        "my-notes",
    )
    record = notes_repository.git.repository_state_path(
        location=RepositoryStateLocation.NOTES_REPOSITORY_RECORD
    )
    record.parent.mkdir(parents=True, exist_ok=True)
    TextFile(path=record).write(text="https://example.com/notes.git\n")

    result = NotesRemoteCheck().result(clone=clone_of(notes_repository))

    assert result.detail == (
        "https://example.com/notes.git (from the pointer on origin's my-notes)"
    )


@pytest.mark.parametrize("is_named", [True, False], ids=["a name", "a URL"])
def test_the_remote_s_url_is_said_without_its_credentials(
    is_named: bool, notes_repository: ScratchRepository
):
    """
    A name says nothing about whose repository it is.
    """
    url = "https://user:secret@example.com/notes.git"
    if is_named:
        notes_repository.add_remote(name=RemoteName.MINE, url=url)
    notes_repository.run_git(
        GitSubcommand.CONFIGURATION,
        PersonalNotesSetting.REMOTE.git_config_key,
        RemoteName.MINE if is_named else url,
    )
    clone = clone_of(notes_repository)

    assert NotesRemoteUrlCheck().result(clone=clone) == CheckResult(
        status=CheckStatus.INFORMATIONAL, detail="https://***@example.com/notes.git"
    )
    assert "secret" not in NotesRemoteCheck().result(clone=clone).detail
