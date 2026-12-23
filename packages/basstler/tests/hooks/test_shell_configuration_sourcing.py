"""
Tests of what sourcing the shell configuration costs, and of the paths it works out
without starting a program for each.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from basstler.bash import Bash
from basstler.locations import BasstlerVariable, ClaudeCodeVariable, PluginLocation
from basstler.text_file import TextFile
from basstler_testing.constants.environment import ConfigurationVariable
from basstler_testing.scratch_repository import ScratchRepository

GIT_TRACE = "GIT_TRACE"
"""
The variable naming the file git logs each of its own runs to.
"""

GIT_RUN_TRACE = "trace: built-in: git "
"""
What git logs once per run of a command built into it; on Windows it also logs where
its programs are.
"""

SOURCING_GIT_RUNS = 5
"""
How many times sourcing the configuration runs git: for the project's top, for its git
directory, and for the notes' branch, path and remote.
"""


@pytest.fixture
def configured_repository(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    A scratch repository carrying the shell configuration.
    """
    scratch_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name
    )
    return scratch_repository


# %% what sourcing costs


def test_sourcing_the_configuration_runs_git_exactly_as_often_as_budgeted(
    configured_repository: ScratchRepository, tmp_path: Path
):
    """
    Every hook and most modules source it, several times a session start, so a new run
    of git fails here rather than slowing them all unnoticed.
    """
    trace = tmp_path / "git-runs"

    configured_repository.configuration_output(command=":", **{GIT_TRACE: str(trace)})

    runs = [
        line
        for line in TextFile(path=trace).read().splitlines()
        if GIT_RUN_TRACE in line
    ]
    assert len(runs) == SOURCING_GIT_RUNS, runs


# %% paths worked out by the shell itself


def test_the_configuration_finds_the_plugin_when_sourced_by_its_bare_name(
    configured_repository: ScratchRepository,
):
    """
    A person already in the hooks' directory names the file alone.
    """
    hooks = configured_repository.plugin_root / PluginLocation.HOOKS.value.name

    plugin_root = subprocess.run(
        Bash.locate(environment=os.environ).command(
            "-c",
            f"source {PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name}"
            f' && printf "%s" "${{{BasstlerVariable.PLUGIN_ROOT}}}"',
        ),
        cwd=hooks,
        capture_output=True,
        encoding="utf-8",
        check=True,
        env=configured_repository.runner_environment(
            **{
                ClaudeCodeVariable.PROJECT_DIRECTORY: str(
                    configured_repository.project_root
                )
            }
        ),
    ).stdout

    assert plugin_root == configured_repository.configuration_value(
        variable_name=BasstlerVariable.PLUGIN_ROOT
    )


def test_an_environment_named_with_a_trailing_slash_keeps_a_lock_of_its_own(
    configured_repository: ScratchRepository,
):
    """
    Without its name the lock would be the directory holding every environment's.
    """
    environment = configured_repository.basstler_home / "environments" / "project"

    lock = configured_repository.configuration_output(
        command=f'printf "%s" "${{{ConfigurationVariable.INSTALL_LOCK}##*/}}"',
        **{BasstlerVariable.ENVIRONMENT_DIRECTORY: f"{environment.as_posix()}/"},
    )

    assert lock == environment.name


def test_every_worktree_of_a_project_names_the_same_environment(
    configured_repository: ScratchRepository,
):
    """
    A worktree's session runs the environment the project's main clone installed.
    """
    configured_repository.write(relative_path="file", content="content\n")
    configured_repository.commit_everything(message="initial commit")
    worktree = configured_repository.project_root.parent / "worktree"
    configured_repository.run_git("worktree", "add", "--quiet", str(worktree))
    command = f'printf "%s" "${{{BasstlerVariable.ENVIRONMENT_DIRECTORY}}}"'

    assert configured_repository.configuration_output(
        command=command, **{ClaudeCodeVariable.PROJECT_DIRECTORY: str(worktree)}
    ) == configured_repository.configuration_output(command=command)
