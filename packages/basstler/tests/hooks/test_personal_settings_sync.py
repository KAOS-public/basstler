"""
Integration tests for the personal Claude Code settings round trip: session-start.sh
writing `.claude/settings.local.json` from the personal-notes branch, and save-personal-
settings.sh pushing local edits back, against a local bare repository.
"""

from __future__ import annotations

import subprocess

import pytest

from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.locations import PluginLocation, ProjectLocation, RepositoryStateLocation

from ..bash_path import BashPath
from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.constants.paths import DatasetLocation, PersonalNotesPath
from basstler_testing.scratch_repository import ScratchRepository

from .test_refused_pushes import run_while_another_writer_saves

PERSONAL_SETTINGS = (DatasetLocation.DIRECTORY / "personal-settings.json").read_text(
    encoding="utf-8"
)
UPDATED_PERSONAL_SETTINGS = (
    DatasetLocation.DIRECTORY / "personal-settings-updated.json"
).read_text(encoding="utf-8")
LOCALLY_EDITED_SETTINGS = (
    DatasetLocation.DIRECTORY / "personal-settings-locally-edited.json"
).read_text(encoding="utf-8")


@pytest.fixture
def settings_repository(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    A scratch repository carrying the real session-start.sh, save-personal-settings.sh
    and the scripts they source, with a notes branch already published to its notes
    remote but carrying no settings yet.

    :param scratch_repository: The initialized scratch repository and notes remote.
    :return: The same repository, ready to run the settings scripts against.
    """
    scratch_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        PluginLocation.SESSION_START_MESSAGES_SCRIPT.name,
        PluginLocation.SESSION_START_SCRIPT.name,
        PluginLocation.PERSONAL_SETTINGS_SAVING_SCRIPT.name,
        PluginLocation.PERSONAL_NOTES_WRITER_SCRIPT.name,
    )
    scratch_repository.write(relative_path="README.md", content="scratch repo\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.publish_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES / "placeholder.md": "notes\n"}
    )
    scratch_repository.resolve_notes_remote_to()
    return scratch_repository


def run_hook(
    repository: ScratchRepository, script_name: str
) -> subprocess.CompletedProcess[str]:
    """
    Run one of the scratch layout's hook scripts.

    Every ``CLAUDE_PERSONAL_NOTES_*`` variable is stripped from the inherited
    environment first, so a value that happens to be set in whoever's shell is running
    the tests can never change what they assert.

    :param repository: A fixture-built scratch repository.
    :param script_name: File name of the script within the plugin's hooks.
    :return: The finished subprocess, whether it succeeded or not.
    """
    return repository.run_hook_script(script_name=script_name)


def local_settings_of(repository: ScratchRepository) -> str:
    """
    Return the project's current `.claude/settings.local.json` content.

    :param repository: The scratch repository to read from.
    :return: The file's content.
    """
    return (repository.project_root / PersonalNotesPath.LOCAL_SETTINGS).read_text(
        encoding="utf-8"
    )


def settings_on_notes_branch(repository: ScratchRepository) -> str:
    """
    Return the settings the notes branch actually carries, read from a fresh checkout of
    the notes remote rather than from what a script reported.

    :param repository: The scratch repository whose notes remote to read.
    :return: The committed content.
    """
    checkout = repository.clone_notes_branch(
        destination=repository.project_root.parent / "settings-verify-checkout"
    )
    return (checkout / PersonalNotesPath.SETTINGS_ON_NOTES_BRANCH).read_text(
        encoding="utf-8"
    )


# %% syncing settings out of the personal-notes branch


def test_writes_the_branch_settings_when_the_project_has_none(
    settings_repository: ScratchRepository,
):
    """
    Writes the branch settings when the project has none.
    """
    settings_repository.update_notes_branch_file(
        relative_path=PersonalNotesPath.SETTINGS_ON_NOTES_BRANCH,
        content=PERSONAL_SETTINGS,
    )

    result = run_hook(settings_repository, PluginLocation.SESSION_START_SCRIPT.name)

    assert result.returncode == 0, result.stderr
    assert local_settings_of(settings_repository) == PERSONAL_SETTINGS
    assert (
        f"local settings:  synced to {PersonalNotesPath.LOCAL_SETTINGS.as_posix()}"
        in result.stdout
    )


def test_writes_no_settings_when_the_branch_has_none(
    settings_repository: ScratchRepository,
):
    """
    Writes no settings when the branch has none.
    """
    result = run_hook(settings_repository, PluginLocation.SESSION_START_SCRIPT.name)

    assert result.returncode == 0, result.stderr
    assert not (
        settings_repository.project_root / PersonalNotesPath.LOCAL_SETTINGS
    ).exists()
    assert (
        f"local settings:  none on '{ScratchBranch.PERSONAL_NOTES}' "
        f"({PersonalNotesPath.SETTINGS_ON_NOTES_BRANCH.as_posix()})" in result.stdout
    )


def test_updates_settings_untouched_since_the_last_sync(
    settings_repository: ScratchRepository,
):
    """
    Updates settings untouched since the last sync.
    """
    settings_repository.update_notes_branch_file(
        relative_path=PersonalNotesPath.SETTINGS_ON_NOTES_BRANCH,
        content=PERSONAL_SETTINGS,
    )
    run_hook(settings_repository, PluginLocation.SESSION_START_SCRIPT.name)
    settings_repository.update_notes_branch_file(
        relative_path=PersonalNotesPath.SETTINGS_ON_NOTES_BRANCH,
        content=UPDATED_PERSONAL_SETTINGS,
    )

    result = run_hook(settings_repository, PluginLocation.SESSION_START_SCRIPT.name)

    assert result.returncode == 0, result.stderr
    assert local_settings_of(settings_repository) == UPDATED_PERSONAL_SETTINGS


def test_keeps_settings_edited_since_the_last_sync(
    settings_repository: ScratchRepository,
):
    """
    Keeps settings edited since the last sync.
    """
    settings_repository.update_notes_branch_file(
        relative_path=PersonalNotesPath.SETTINGS_ON_NOTES_BRANCH,
        content=PERSONAL_SETTINGS,
    )
    run_hook(settings_repository, PluginLocation.SESSION_START_SCRIPT.name)
    settings_repository.write(
        relative_path=PersonalNotesPath.LOCAL_SETTINGS, content=LOCALLY_EDITED_SETTINGS
    )
    settings_repository.update_notes_branch_file(
        relative_path=PersonalNotesPath.SETTINGS_ON_NOTES_BRANCH,
        content=UPDATED_PERSONAL_SETTINGS,
    )

    result = run_hook(settings_repository, PluginLocation.SESSION_START_SCRIPT.name)

    assert result.returncode == 0, result.stderr
    assert local_settings_of(settings_repository) == LOCALLY_EDITED_SETTINGS
    assert (
        f"local settings:  kept local edits to {PersonalNotesPath.LOCAL_SETTINGS.as_posix()} - run "
        "save-personal-settings.sh to push them" in result.stdout
    )


def test_keeps_settings_that_were_never_synced(
    settings_repository: ScratchRepository,
):
    """
    Keeps settings that were never synced.
    """
    settings_repository.write(
        relative_path=PersonalNotesPath.LOCAL_SETTINGS, content=LOCALLY_EDITED_SETTINGS
    )
    settings_repository.update_notes_branch_file(
        relative_path=PersonalNotesPath.SETTINGS_ON_NOTES_BRANCH,
        content=PERSONAL_SETTINGS,
    )

    result = run_hook(settings_repository, PluginLocation.SESSION_START_SCRIPT.name)

    assert result.returncode == 0, result.stderr
    assert local_settings_of(settings_repository) == LOCALLY_EDITED_SETTINGS


# %% saving local settings back to the personal-notes branch


def test_saves_local_settings_to_the_branch(settings_repository: ScratchRepository):
    """
    Saves local settings to the branch.
    """
    settings_repository.write(
        relative_path=PersonalNotesPath.LOCAL_SETTINGS, content=PERSONAL_SETTINGS
    )

    result = run_hook(
        settings_repository, PluginLocation.PERSONAL_SETTINGS_SAVING_SCRIPT.name
    )

    assert result.returncode == 0, result.stderr
    assert settings_on_notes_branch(settings_repository) == PERSONAL_SETTINGS


def test_saved_settings_are_no_longer_treated_as_local_edits(
    settings_repository: ScratchRepository,
):
    """
    Saved settings are no longer treated as local edits.
    """
    settings_repository.write(
        relative_path=PersonalNotesPath.LOCAL_SETTINGS, content=LOCALLY_EDITED_SETTINGS
    )
    run_hook(settings_repository, PluginLocation.PERSONAL_SETTINGS_SAVING_SCRIPT.name)
    settings_repository.update_notes_branch_file(
        relative_path=PersonalNotesPath.SETTINGS_ON_NOTES_BRANCH,
        content=UPDATED_PERSONAL_SETTINGS,
    )

    result = run_hook(settings_repository, PluginLocation.SESSION_START_SCRIPT.name)

    assert result.returncode == 0, result.stderr
    assert local_settings_of(settings_repository) == UPDATED_PERSONAL_SETTINGS


def test_saving_without_local_settings_fails_with_a_clear_message(
    settings_repository: ScratchRepository,
):
    """
    Saving without local settings fails with a clear message.
    """
    result = run_hook(
        settings_repository, PluginLocation.PERSONAL_SETTINGS_SAVING_SCRIPT.name
    )

    assert result.returncode == 1
    assert result.stderr.startswith(
        f"No {PersonalNotesPath.LOCAL_SETTINGS.as_posix()} at the project root "
        f"({BashPath(path=settings_repository.project_root / PersonalNotesPath.LOCAL_SETTINGS).text})"
        " - nothing to save.\n"
    )


@pytest.mark.parametrize(
    "theirs", [UPDATED_PERSONAL_SETTINGS, None], ids=["edited", "removed"]
)
def test_settings_another_session_saves_meanwhile_are_not_replaced(
    settings_repository: ScratchRepository, theirs: str | None
):
    """
    A save stops where another session saves or removes the settings between its fetch
    and its push, and leaves both versions where they are.
    """
    settings_repository.update_notes_branch_file(
        relative_path=PersonalNotesPath.SETTINGS_ON_NOTES_BRANCH,
        content=PERSONAL_SETTINGS,
    )
    settings_repository.write(
        relative_path=PersonalNotesPath.LOCAL_SETTINGS, content=LOCALLY_EDITED_SETTINGS
    )

    result = run_while_another_writer_saves(
        settings_repository,
        script_name=PluginLocation.PERSONAL_SETTINGS_SAVING_SCRIPT.name,
        saved_path=PersonalNotesPath.SETTINGS_ON_NOTES_BRANCH,
        content=theirs,
    )

    assert result.returncode == 1
    assert (
        settings_repository.published_file(
            path=PersonalNotesPath.SETTINGS_ON_NOTES_BRANCH
        )
        == theirs
    )
    assert local_settings_of(settings_repository) == LOCALLY_EDITED_SETTINGS


# %% where the sync stamp lives


def test_records_the_settings_stamp_in_the_git_directory(
    settings_repository: ScratchRepository,
):
    """
    Records the settings stamp in the git directory.
    """
    settings_repository.update_notes_branch_file(
        relative_path=PersonalNotesPath.SETTINGS_ON_NOTES_BRANCH,
        content=PERSONAL_SETTINGS,
    )

    result = run_hook(settings_repository, PluginLocation.SESSION_START_SCRIPT.name)

    assert result.returncode == 0, result.stderr
    stamp = settings_repository.git.repository_state_path(
        location=RepositoryStateLocation.PERSONAL_SETTINGS_SYNC_STAMP
    )
    assert (
        stamp.read_text(encoding="utf-8").strip()
        == settings_repository.run_git(
            GitSubcommand.HASH_OBJECT, PersonalNotesPath.LOCAL_SETTINGS.as_posix()
        ).stdout.strip()
    )
    assert not (
        settings_repository.project_root
        / ProjectLocation.CLAUDE_CODE_DIRECTORY
        / ".personal-settings-sync-hash"
    ).exists()


# %% the project's commit hooks


def test_the_projects_commit_hooks_do_not_stop_saving_settings(
    settings_repository: ScratchRepository,
):
    """
    The project's pre-commit checks do not run on the notes branch, which carries none
    of the files they check.
    """
    settings_repository.reject_every_commit()
    settings_repository.write(
        relative_path=PersonalNotesPath.LOCAL_SETTINGS, content=PERSONAL_SETTINGS
    )

    result = run_hook(
        settings_repository, PluginLocation.PERSONAL_SETTINGS_SAVING_SCRIPT.name
    )

    assert result.returncode == 0, result.stderr
    assert settings_on_notes_branch(settings_repository) == PERSONAL_SETTINGS
