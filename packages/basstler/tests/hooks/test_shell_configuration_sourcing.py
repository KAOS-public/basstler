"""
Tests of what sourcing the shell configuration costs, and of the paths it works out
without starting a program for each.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import replace
from enum import StrEnum
from pathlib import Path

import pytest

from basstler.bash import Bash, LocatedProgram
from basstler.environment import UserDirectoryVariable
from basstler.git.commands import GitCommandRunner
from basstler.git.environment import GitVariable
from basstler.git_vocabulary.configuration import GitConfigurationKey
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.reference import ReferenceNamespace, SymbolicReference
from basstler.git_vocabulary.subcommand import GitSubcommand, WorktreeAction
from basstler.locations import BasstlerVariable, ClaudeCodeVariable, PluginLocation
from basstler.text_file import TextFile
from basstler_testing.constants.environment import ConfigurationVariable
from basstler_testing.executable_stubs import NEEDS_SCRIPT_AS_EXECUTABLE
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.started_by_git import GitStart, add_linked_worktree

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

    configured_repository.configuration_output(
        command=":", **{GitVariable.TRACE: str(trace)}
    )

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


class PathSpelling(StrEnum):
    """
    The ways a caller may write a directory's path.
    """

    NATIVE = "native"
    """
    With the platform's own separator, ``\\`` on Windows.
    """

    FORWARD_SLASHES = "forward_slashes"
    """
    With ``/`` on every platform, after the drive on Windows.
    """

    SHELL = "shell"
    """
    As the shell prints its own working directory, the drive a directory on Windows.
    """

    def of_directory(self, *, directory: Path) -> str:
        """
        :param directory: An existing directory.
        :return: Its path, spelled this way.
        """
        if self is PathSpelling.NATIVE:
            return os.fspath(directory)
        if self is PathSpelling.FORWARD_SLASHES:
            return directory.as_posix()
        return subprocess.run(
            Bash.locate(environment=os.environ).command("-c", "pwd"),
            cwd=directory,
            capture_output=True,
            encoding="utf-8",
            check=True,
        ).stdout.removesuffix("\n")


@pytest.mark.parametrize("spelling", PathSpelling)
def test_the_configuration_finds_the_plugin_however_its_path_is_written(
    configured_repository: ScratchRepository, spelling: PathSpelling
):
    """
    The plugin's two directories are always written as the shell writes them.
    """
    hooks = configured_repository.plugin_root / PluginLocation.HOOKS.value.name
    script = os.sep.join(
        (
            spelling.of_directory(directory=hooks),
            PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        )
    )

    directories = subprocess.run(
        Bash.locate(environment=os.environ).command(
            "-c",
            'source "$1" && printf "%s\\n" "${HOOKS_DIR}" "${PLUGIN_ROOT}"',
            "-",
            script,
        ),
        cwd=configured_repository.project_root,
        capture_output=True,
        encoding="utf-8",
        check=True,
        env=configured_repository.runner_environment(),
    ).stdout.splitlines()

    assert directories == [
        PathSpelling.SHELL.of_directory(directory=directory)
        for directory in (hooks, configured_repository.plugin_root)
    ]


@pytest.mark.parametrize("spelling", PathSpelling)
@pytest.mark.parametrize("trailing_separators", [0, 1, 2])
def test_an_environments_lock_is_named_after_it_however_its_path_is_written(
    configured_repository: ScratchRepository,
    spelling: PathSpelling,
    trailing_separators: int,
):
    """
    Without its name the lock would be the directory holding every environment's.
    """
    environment = configured_repository.basstler_home / "environments" / "project"
    environment.mkdir(parents=True)
    path = spelling.of_directory(directory=environment)
    separator = os.sep if spelling is PathSpelling.NATIVE else "/"

    lock = configured_repository.configuration_output(
        command=f'printf "%s" "${{{ConfigurationVariable.INSTALL_LOCK}##*/}}"',
        **{
            BasstlerVariable.ENVIRONMENT_DIRECTORY: path
            + separator * trailing_separators
        },
    )

    assert lock == environment.name


# %% the name of a project's environment


@pytest.mark.parametrize(
    ("git_directory", "environment_name"),
    [
        ("/srv/project/.git", "project-1498986909"),
        ("/srv/project.git", "project.git-742784620"),
        ("/.git", "/-1713039686"),
        ("D:/project/.git", "project-3433605765"),
        ("D:/.git", "D:-2642159397"),
    ],
)
def test_a_projects_environment_keeps_its_name(
    configured_repository: ScratchRepository, git_directory: str, environment_name: str
):
    """
    Another name would leave every installed environment behind.
    """
    assert (
        configured_repository.configuration_output(
            command=f'REPOSITORY_COMMON_DIRECTORY="{git_directory}"'
            ' && basstler_environment_name "$(basstler_project_directory)"',
        )
        == f"{environment_name}\n"
    )


@NEEDS_SCRIPT_AS_EXECUTABLE
@pytest.mark.parametrize(
    ("from_a_worktree", "git_names_its_directory"),
    [(False, False), (True, False), (False, True)],
)
def test_a_projects_directories_are_the_same_with_an_old_git(
    configured_repository: ScratchRepository,
    tmp_path: Path,
    request: pytest.FixtureRequest,
    from_a_worktree: bool,
    git_names_its_directory: bool,
):
    """
    Git before 2.31 does not know the option asking for an absolute path, and answers
    alike in every project. A git hook hands on the directory git works in.
    """
    overrides = {}
    if git_names_its_directory:
        overrides[GitVariable.DIRECTORY] = ".git"
        overrides[GitVariable.COMMON_DIRECTORY] = ".git"
    if from_a_worktree:
        worktree = tmp_path / "topic"
        configured_repository.run_git(
            GitSubcommand.COMMIT,
            GitOption.QUIET,
            GitOption.ALLOW_EMPTY,
            GitOption.MESSAGE,
            "One",
        )
        configured_repository.run_git(
            GitSubcommand.WORKTREE,
            WorktreeAction.ADD,
            GitOption.QUIET,
            worktree.as_posix(),
        )
        overrides[ClaudeCodeVariable.PROJECT_DIRECTORY] = worktree.as_posix()
    command = (
        'printf "%s\\n" "${REPOSITORY_STATE_DIRECTORY}" "$(basstler_project_directory)"'
    )
    with_a_newer_git = configured_repository.configuration_output(
        command=command, **overrides
    )
    request.getfixturevalue("old_git")

    assert (
        configured_repository.configuration_output(command=command, **overrides)
        == with_a_newer_git
    )


@NEEDS_SCRIPT_AS_EXECUTABLE
@pytest.mark.usefixtures("old_git")
def test_an_old_git_is_asked_in_the_project_not_where_the_session_is(
    configured_repository: ScratchRepository, tmp_path: Path
):
    """
    Its answer, ``.git``, would name the repository the hook was started in.
    """
    project = tmp_path / "another-project"
    configured_repository.run_git(
        GitSubcommand.INITIALIZE, GitOption.QUIET, project.as_posix()
    )

    found = configured_repository.configuration_output(
        command='printf "%s" "$(basstler_project_directory)"',
        **{ClaudeCodeVariable.PROJECT_DIRECTORY: project.as_posix()},
    )

    assert found == project.resolve().as_posix()


@NEEDS_SCRIPT_AS_EXECUTABLE
@pytest.mark.usefixtures("old_git")
def test_an_old_git_that_trusts_only_the_project_finds_its_directory(
    configured_repository: ScratchRepository, tmp_path: Path
):
    """
    Debian 11's git 2.30.2 refuses another user's repository unless ``safe.directory``
    names it, and asked inside ``.git`` it looks for that path instead.
    """
    configuration = tmp_path / "git" / "config"
    configuration.parent.mkdir()
    configured_repository.run_git(
        GitSubcommand.CONFIGURATION,
        GitOption.FILE,
        configuration.as_posix(),
        GitConfigurationKey.SAFE_DIRECTORY,
        configured_repository.project_root.resolve().as_posix(),
    )

    found = configured_repository.configuration_output(
        command='printf "%s" "$(basstler_project_directory)"',
        **{
            UserDirectoryVariable.CONFIGURATION_HOME.variable: tmp_path.as_posix(),
            GitVariable.ASSUME_DIFFERENT_OWNER: "1",
        },
    )

    assert found == configured_repository.project_root.resolve().as_posix()


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_common_directory_that_is_not_there_is_named_the_same_with_an_old_git(
    configured_repository: ScratchRepository, request: pytest.FixtureRequest
):
    """
    A relative ``GIT_COMMON_DIR`` seen from a folder below the project's top names none.
    """
    folder = configured_repository.project_root / "folder"
    folder.mkdir()
    overrides = {
        ClaudeCodeVariable.PROJECT_DIRECTORY: folder.as_posix(),
        GitVariable.COMMON_DIRECTORY: "../.git",
    }
    command = 'printf "%s" "${REPOSITORY_COMMON_DIRECTORY}"'
    with_a_newer_git = configured_repository.configuration_output(
        command=command, **overrides
    )
    request.getfixturevalue("old_git")

    with_an_old_git = configured_repository.configuration_output(
        command=command, **overrides
    )

    assert Path(with_an_old_git).resolve() == Path(with_a_newer_git).resolve()


# %% started by git itself


@pytest.mark.parametrize("start", GitStart)
@pytest.mark.parametrize("project_is_the_worktree", [True, False])
def test_git_works_in_the_project_whatever_its_environment_names(
    configured_repository: ScratchRepository,
    start: GitStart,
    project_is_the_worktree: bool,
):
    """
    The index of a commit stays named for a check of that commit, in its own worktree.
    """
    configured_repository.write(relative_path="a-file", content="a line\n")
    configured_repository.commit_everything(message="initial commit")
    worktree = add_linked_worktree(
        checkout=configured_repository.project_root, branch="linked"
    )
    project = (
        worktree if project_is_the_worktree else configured_repository.project_root
    )
    variables = start.variables(checkout=worktree)

    shown = replace(configured_repository, project_root=worktree).configuration_output(
        command=(
            f'printf "%s\\n" "${{{GitVariable.INDEX_FILE}:-}}"'
            f" && {LocatedProgram.GIT} {GitSubcommand.REVISION_PARSE}"
            f" {GitOption.TOP_LEVEL} {GitOption.FULL_REFERENCE_NAME}"
            f" {SymbolicReference.HEAD}"
        ),
        **variables,
        **{ClaudeCodeVariable.PROJECT_DIRECTORY: str(project)},
    )

    index = variables.get(GitVariable.INDEX_FILE, "") if project == worktree else ""
    branch = GitCommandRunner(working_directory=project).checked_out_branch()
    assert shown.splitlines() == [
        index,
        project.resolve().as_posix(),
        f"{ReferenceNamespace.BRANCHES}/{branch}",
    ]
