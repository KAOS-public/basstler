"""
Tests for repository-attached.sh, the hook that sets up a repository attached while a
session runs, as session-start.sh does for the one a session starts in.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from basstler.bash import Bash
from basstler.git_configuration import GitConfigurationKey
from basstler.git_subcommand import GitSubcommand
from basstler.locations import BasstlerVariable, PluginLocation, ProjectLocation
from basstler.playbook.hook_event import HookEvent
from basstler.session_tool import CloudSessionTool

from basstler_testing.constants.environment import (
    ConfigurationVariable,
    ScrubbedEnvironmentPrefix,
)
from basstler_testing.plugin_hooks import registered_hook_groups
from basstler_testing.scratch_repository import (
    SCRATCH_IDENTITY,
    GitIdentity,
    ScratchRepository,
)
from basstler_testing.script_runner import BashScriptRunner

# %% the scratch layout


@pytest.fixture
def recorded_identity() -> GitIdentity:
    """
    :return: The identity the notes branch records, another than the clone's own.
    """
    return GitIdentity(name="Ada Lovelace", email="ada@example.com")


@pytest.fixture
def attached_repository(
    scratch_repository: ScratchRepository, recorded_identity: GitIdentity
) -> ScratchRepository:
    """
    :param scratch_repository: The initialized scratch repository and notes remote.
    :param recorded_identity: The identity the notes branch records.
    :return: A clone whose notes branch records an identity the clone does not have.
    """
    scratch_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        PluginLocation.SESSION_START_MESSAGES_SCRIPT.name,
        PluginLocation.SESSION_START_SCRIPT.name,
        PluginLocation.REPOSITORY_ATTACHED_SCRIPT.name,
    )
    scratch_repository.write_setup_prerequisites()
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.resolve_notes_remote_to()
    scratch_repository.publish_notes_branch(
        files={
            ProjectLocation.PERSONAL_NOTES_DOCUMENT: "personal notes\n",
            ProjectLocation.GIT_IDENTITY: recorded_identity.to_git_config_file(),
        }
    )
    scratch_repository.clear_local_git_identity()
    return scratch_repository


@pytest.fixture
def start_directory(tmp_path: Path) -> Path:
    """
    :return: The directory the session starts in, which no git work tree contains.
    """
    directory = tmp_path / "start-directory"
    directory.mkdir()
    return directory


def run_hook(
    repository: ScratchRepository,
    *,
    script: PluginLocation,
    start_directory: Path,
    hook_input: str = "",
    **environment: str,
) -> subprocess.CompletedProcess[str]:
    """
    :param repository: The repository whose plugin and package home are used.
    :param script: The hook's script.
    :param start_directory: The directory the session started in.
    :param hook_input: What Claude Code tells the hook on standard input.
    :param environment: Variables to set for the run.
    :return: The finished hook.
    """
    return BashScriptRunner(
        project_root=start_directory,
        removed_variable_prefixes=tuple(ScrubbedEnvironmentPrefix),
        script_path=repository.plugin_root / script,
        standard_input=hook_input,
    ).run(**{**repository.layout_variables, **environment})


def registration_of(directory: Path) -> str:
    """
    :param directory: The clone the session registers.
    :return: What Claude Code tells a hook that runs after the registering call.
    """
    return json.dumps(
        {
            "hook_event_name": HookEvent.POST_TOOL_USE,
            "tool_name": CloudSessionTool.REGISTER_REPOSITORY_ROOT,
            "tool_input": {"directory": directory.as_posix()},
        }
    )


def exported_value(environment_file: Path, *, variable_name: str) -> str:
    """
    :param environment_file: The file every command of the session reads first.
    :param variable_name: The variable to read.
    :return: The variable's value in a command of the session.
    """
    return subprocess.run(
        Bash.locate(environment=os.environ).command(
            "-c",
            f'source "$0" && printf "%s" "${{{variable_name}:-}}"',
            environment_file,
        ),
        capture_output=True,
        encoding="utf-8",
        check=True,
        env={
            name: value
            for name, value in os.environ.items()
            if not name.startswith(tuple(ScrubbedEnvironmentPrefix))
        },
    ).stdout


# %% the identity commits are authored with


def test_an_attached_clone_gets_the_recorded_identity(
    attached_repository: ScratchRepository,
    start_directory: Path,
    recorded_identity: GitIdentity,
):
    """
    A commit in a clone attached mid-session is authored by the recorded person.
    """
    assert attached_repository.local_git_identity() is None

    result = run_hook(
        attached_repository,
        script=PluginLocation.REPOSITORY_ATTACHED_SCRIPT,
        start_directory=start_directory,
        hook_input=registration_of(attached_repository.project_root),
    )

    assert result.returncode == 0, result.stderr
    assert attached_repository.local_git_identity() == recorded_identity


def test_an_attached_clone_keeps_an_identity_it_already_has(
    attached_repository: ScratchRepository, start_directory: Path
):
    """
    An identity set in the clone on purpose is not replaced by the recorded one.
    """
    for key, value in (
        (GitConfigurationKey.USER_NAME, SCRATCH_IDENTITY.name),
        (GitConfigurationKey.USER_EMAIL, SCRATCH_IDENTITY.email),
    ):
        attached_repository.run_git(GitSubcommand.CONFIGURATION, key, value)
    assert attached_repository.local_git_identity() == SCRATCH_IDENTITY

    result = run_hook(
        attached_repository,
        script=PluginLocation.REPOSITORY_ATTACHED_SCRIPT,
        start_directory=start_directory,
        hook_input=registration_of(attached_repository.project_root),
    )

    assert result.returncode == 0, result.stderr
    assert attached_repository.local_git_identity() == SCRATCH_IDENTITY


def test_a_registration_without_a_directory_says_what_to_run(
    attached_repository: ScratchRepository, start_directory: Path
):
    """
    Where the call names no clone, the session is told which script sets one up.
    """
    result = run_hook(
        attached_repository,
        script=PluginLocation.REPOSITORY_ATTACHED_SCRIPT,
        start_directory=start_directory,
        hook_input=json.dumps({"tool_input": {"repo": "a-repository"}}),
    )

    told = json.loads(result.stdout)["hookSpecificOutput"]
    assert told["hookEventName"] == HookEvent.POST_TOOL_USE
    assert PluginLocation.SESSION_START_SCRIPT.name in told["additionalContext"]
    assert attached_repository.local_git_identity() is None


# %% the variables the session's commands read


def test_a_session_started_outside_a_repository_learns_the_interpreter(
    attached_repository: ScratchRepository, start_directory: Path, tmp_path: Path
):
    """
    Commands of a session started outside any repository find the package's interpreter
    once a repository is attached.
    """
    environment_file = tmp_path / "session-environment"
    started = run_hook(
        attached_repository,
        script=PluginLocation.SESSION_START_SCRIPT,
        start_directory=start_directory,
        **{ScrubbedEnvironmentPrefix.ENVIRONMENT_FILE: str(environment_file)},
    )
    assert (started.returncode, started.stdout, started.stderr) == (0, "", "")
    environment_directory = exported_value(
        environment_file, variable_name=BasstlerVariable.ENVIRONMENT_DIRECTORY
    )
    assert (
        exported_value(environment_file, variable_name=ConfigurationVariable.PYTHON)
        == ""
    )

    attached_repository.install_package()
    interpreter = attached_repository.install_package_environment(
        **{BasstlerVariable.ENVIRONMENT_DIRECTORY: environment_directory}
    )

    assert (
        Path(
            exported_value(environment_file, variable_name=ConfigurationVariable.PYTHON)
        )
        == interpreter
    )


def test_an_attached_clone_uses_the_environment_the_session_was_told_of(
    attached_repository: ScratchRepository, start_directory: Path, tmp_path: Path
):
    """
    The package is installed where the session's commands look for it, not into an
    environment of the attached clone's own.
    """
    environment_file = tmp_path / "session-environment"
    run_hook(
        attached_repository,
        script=PluginLocation.SESSION_START_SCRIPT,
        start_directory=start_directory,
        **{ScrubbedEnvironmentPrefix.ENVIRONMENT_FILE: str(environment_file)},
    )
    environment_directory = Path(
        exported_value(
            environment_file, variable_name=BasstlerVariable.ENVIRONMENT_DIRECTORY
        )
    )
    attached_repository.install_package()
    attached_repository.install_package_environment(
        **{BasstlerVariable.ENVIRONMENT_DIRECTORY: str(environment_directory)}
    )

    run_hook(
        attached_repository,
        script=PluginLocation.REPOSITORY_ATTACHED_SCRIPT,
        start_directory=start_directory,
        hook_input=registration_of(attached_repository.project_root),
    )

    assert list(environment_directory.parent.iterdir()) == [environment_directory]


# %% the registration


def test_the_hook_runs_after_a_clone_is_registered():
    """
    The plugin runs the script after the call that registers an attached clone.
    """
    (group,) = registered_hook_groups(HookEvent.POST_TOOL_USE)

    assert group.matcher == CloudSessionTool.REGISTER_REPOSITORY_ROOT
