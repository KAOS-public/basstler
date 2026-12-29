"""
Tests that the hooks work in a folder whose path Git Bash hands to git and Python as it
spells it itself, for the characters the folder's name holds.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.environment import UserDirectoryVariable
from basstler.locations import (
    PackageLocation,
    PluginLocation,
    ProjectLocation,
    WorkspaceLocation,
)
from basstler_testing.constants.environment import ConfigurationVariable
from basstler_testing.constants.notes import ClaudeLocalSection
from basstler_testing.constants.paths import PersonalNotesPath
from basstler_testing.scratch_repository import ScratchRepository
from basstler.text_file import TextFile

from ..bash_path import BashPath
from .test_basstler_entry_point import MODULE_WITH_HELP, run_entry_point
from .test_session_start import run_session_start

UNTRANSLATED_FOLDER_NAMES = ["a user's files", "files [1]"]
"""
Names of folders Git Bash translates no path into.
"""


@pytest.fixture(params=UNTRANSLATED_FOLDER_NAMES)
def untranslated_folder(tmp_path: Path, request: pytest.FixtureRequest) -> Path:
    """
    :param tmp_path: pytest's per-test temporary directory.
    :param request: Names the folder.
    :return: The folder, in *tmp_path*.
    """
    folder = tmp_path / request.param
    folder.mkdir()
    return folder


# %% the plugin, the project and the package's home in such a folder


@pytest.fixture
def repository_in_untranslated_folder(untranslated_folder: Path) -> ScratchRepository:
    """
    :param untranslated_folder: The folder holding the whole layout.
    :return: A scratch repository with the package and the scripts a session starts with.
    """
    repository = ScratchRepository.create(parent_directory=untranslated_folder)
    repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        PluginLocation.SESSION_START_MESSAGES_SCRIPT.name,
        PluginLocation.SESSION_START_SCRIPT.name,
        PluginLocation.SESSION_RULES.name,
        PluginLocation.ENTRY_POINT_SCRIPT.name,
    )
    repository.install_package()
    repository.install_package_environment()
    return repository


def test_a_session_start_loads_the_notes(
    repository_in_untranslated_folder: ScratchRepository,
):
    """
    A session start in such a folder loads the personal notes.
    """
    repository = repository_in_untranslated_folder
    notes = "personal notes\n"
    repository.publish_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES_DOCUMENT: notes}
    )
    repository.resolve_notes_remote_to()

    result = run_session_start(repository)

    local_instructions = repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
    assert local_instructions.exists(), result.stderr
    assert (
        ClaudeLocalSection.PERSONAL_NOTES.within(
            text=TextFile(path=local_instructions).read()
        )
        == notes
    )


def test_the_entry_point_runs_a_module(
    repository_in_untranslated_folder: ScratchRepository,
):
    """
    The package's modules are found in such a folder.
    """
    result = run_entry_point(
        repository_in_untranslated_folder, MODULE_WITH_HELP, "--help"
    )

    assert f"basstler.{MODULE_WITH_HELP}" in result.stdout, result.stderr


# %% only the user's own directory in such a folder


def test_a_program_finds_the_package_s_home(
    scratch_repository: ScratchRepository, untranslated_folder: Path
):
    """
    A user whose name holds such a character works in a project elsewhere: what the
    hooks have a program make in the package's home is made there.
    """
    scratch_repository.configuration_output(
        command=f'git init --quiet "${{{ConfigurationVariable.HOME}}}"',
        **{
            ConfigurationVariable.HOME: "",
            UserDirectoryVariable.DATA_HOME.variable: BashPath(
                path=untranslated_folder
            ).text,
        },
    )

    home = untranslated_folder / PackageLocation.DIRECTORY.name
    assert (home / WorkspaceLocation.GIT_DIRECTORY).is_dir()
