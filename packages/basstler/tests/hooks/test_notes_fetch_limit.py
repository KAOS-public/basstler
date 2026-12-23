"""
Tests for how long the hooks wait for a personal-notes remote that never answers.
"""

from __future__ import annotations

from pathlib import Path
from time import monotonic

import pytest

from basstler.locations import PluginLocation
from basstler.network_timeout import NETWORK_TIMEOUT
from basstler.shell_configuration import (
    PersonalNotesSetting,
    ShellConfigurationFunction,
)
from basstler_testing.constants.environment import SearchPathVariable
from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.executable_stubs import path_hiding_executables
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.silent_server import silent_server

FETCH_OUTCOME = (
    f"{ShellConfigurationFunction.FETCH_PERSONAL_NOTES_BRANCH} && echo fetched "
    "|| echo missed"
)
"""
Fetches the notes and prints whether that worked.
"""


@pytest.fixture
def published_notes(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    :return: A scratch repository whose configured notes remote has the notes branch.
    """
    scratch_repository.write(relative_path="README.md", content="scratch\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.publish_notes_branch(files={"notes.md": "- a rule\n"})
    scratch_repository.resolve_notes_remote_to()
    return scratch_repository


# %% a remote that never answers


def test_a_limited_fetch_gives_up_on_a_remote_that_never_answers(
    published_notes: ScratchRepository,
):
    """
    The fetch ends as one that failed.
    """
    with silent_server() as port:
        published_notes.run_git(
            "config",
            PersonalNotesSetting.REMOTE.git_config_key,
            f"git://127.0.0.1:{port}/notes",
        )

        outcome = published_notes.configuration_output(
            command=f"limit_notes_fetches 1 && {{ {FETCH_OUTCOME}; }}"
        )

    assert outcome == "missed\n"


def test_a_session_start_waits_for_the_notes_as_long_as_the_package_does(
    published_notes: ScratchRepository,
):
    """
    One remote that never answers holds the session for one network timeout.
    """
    published_notes.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        PluginLocation.SESSION_START_MESSAGES_SCRIPT.name,
        PluginLocation.SESSION_START_SCRIPT.name,
    )
    published_notes.run_git("checkout", "--quiet", ScratchBranch.WORK)
    with silent_server() as port:
        published_notes.run_git(
            "config",
            PersonalNotesSetting.REMOTE.git_config_key,
            f"git://127.0.0.1:{port}/notes",
        )
        started = monotonic()

        result = published_notes.run_hook_script(
            script_name=PluginLocation.SESSION_START_SCRIPT.name
        )
        waited = monotonic() - started

    assert result.returncode == 0, result.stderr
    assert NETWORK_TIMEOUT.seconds <= waited < 2 * NETWORK_TIMEOUT.seconds


# %% a remote that answers


def test_a_limited_fetch_brings_the_notes(published_notes: ScratchRepository):
    """
    The limit changes nothing for a remote that answers within it.
    """
    outcome = published_notes.configuration_output(
        command=f"limit_notes_fetches 30 && {{ {FETCH_OUTCOME}; }}"
    )

    assert outcome == "fetched\n"


def test_a_machine_without_the_timeout_command_fetches_without_a_limit(
    published_notes: ScratchRepository, tmp_path: Path
):
    """
    Notes that load slowly there are better than none.
    """
    outcome = published_notes.configuration_output(
        command=f"limit_notes_fetches 30 && {{ {FETCH_OUTCOME}; }}",
        **{
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: path_hiding_executables(
                tmp_path, "timeout"
            )
        },
    )

    assert outcome == "fetched\n"
