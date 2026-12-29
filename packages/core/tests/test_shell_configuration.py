"""
Tests for naming files on the branches the shell configuration fetches, and for the
personal-notes settings it resolves.
"""

from __future__ import annotations

import subprocess
from pathlib import Path, PureWindowsPath

import pytest

from basstler.bash import LocatedProgram
from basstler.git_vocabulary.configuration import GitConfigurationKey
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteAction
from basstler.locations import (
    PluginLocation,
    ProjectLocation,
    RepositoryStateLocation,
)
from basstler.text_file import TextFile
from basstler.shell_configuration import (
    FetchedBranchReference,
    PersonalNotesSetting,
    git_value,
)

from basstler_testing.constants.notes import (
    KEPT_NOTES_PATH,
    AddressOfNoRepository,
    AddressOnThisComputer,
)
from basstler_testing.constants.paths import RepositoryLocation
from basstler_testing.constants.stack import RemoteName
from basstler_testing.executable_stubs import NEEDS_SCRIPT_AS_EXECUTABLE
from basstler_testing.started_by_git import GitStart, add_linked_worktree

FORK_REMOTE_URL = "https://github.com/some-user/some-repository.git"
"""
The GitHub URL the fork's ``origin`` names.
"""

SEPARATE_NOTES_REPOSITORY_URL = "https://github.com/some-user/some-repository-notes"
"""
The separate notes repository origin's pointer names.
"""

RESOLVE_CONFIG_SCRIPT = (
    RepositoryLocation.HOOKS / PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name
)
"""
The shell configuration the hooks source.
"""


def run_git(clone: Path, *arguments: str) -> None:
    """
    :param clone: The clone to run in.
    :param arguments: The git subcommand and its arguments.
    """
    subprocess.run(
        [LocatedProgram.GIT, *arguments], cwd=clone, check=True, encoding="utf-8"
    )


@pytest.fixture
def clone(tmp_path: Path) -> Path:
    """
    :param tmp_path: pytest's per-test temporary directory.
    :return: An initialized clone with no remote and no settings of its own.
    """
    run_git(tmp_path, GitSubcommand.INITIALIZE, GitOption.QUIET)
    return tmp_path


@pytest.fixture
def clone_with_fork_remote(clone: Path) -> Path:
    """
    :param clone: The clone to add the remote to.
    :return: The same clone, its ``origin`` naming a GitHub URL.
    """
    run_git(
        clone,
        GitSubcommand.REMOTE,
        RemoteAction.ADD,
        RemoteName.ORIGIN,
        FORK_REMOTE_URL,
    )
    return clone


# %% git tree paths


def test_a_file_on_the_fetched_branch_is_named_with_slashes_from_a_windows_path():
    """
    Git names a file in a tree with ``/`` on every platform, so a path Windows built
    with ``\\`` names no file.
    """
    windows_path = PureWindowsPath(*ProjectLocation.PERSONAL_STACK_CONFIGURATION.parts)

    assert FetchedBranchReference.PERSONAL_NOTES.file_at(path=windows_path) == (
        f"{FetchedBranchReference.PERSONAL_NOTES}:"
        f"{ProjectLocation.PERSONAL_STACK_CONFIGURATION.as_posix()}"
    )


# %% reading a value out of the clone


def test_a_value_git_cannot_answer_is_reported_rather_than_raised(
    clone: Path,
) -> None:
    """
    Both callers fall through to something else when git has no answer, so an unset key
    and an unknown remote have to come back as nothing at all.
    """
    root = clone
    assert (
        git_value(root, GitSubcommand.CONFIGURATION, GitOption.GET, "claude.notSet")
        is None
    )
    assert (
        git_value(root, GitSubcommand.REMOTE, RemoteAction.GET_URL, "no-such-remote")
        is None
    )


def test_a_value_git_does_answer_comes_back_trimmed(
    clone_with_fork_remote: Path,
) -> None:
    """
    The answer is the value itself, without the newline git writes after it.
    """
    root = clone_with_fork_remote
    assert (
        git_value(root, GitSubcommand.REMOTE, RemoteAction.GET_URL, RemoteName.ORIGIN)
        == FORK_REMOTE_URL
    )


@pytest.mark.parametrize("start", GitStart)
def test_a_value_is_the_named_clone_s_whatever_git_s_environment_names(
    clone_with_fork_remote: Path,
    tmp_path_factory: pytest.TempPathFactory,
    start: GitStart,
) -> None:
    """
    A command git starts in one repository can be about another.
    """
    root = clone_with_fork_remote
    another = tmp_path_factory.mktemp("another") / "clone"
    another.mkdir()
    run_git(another, GitSubcommand.INITIALIZE, GitOption.QUIET)
    run_git(
        another,
        GitSubcommand.REMOTE,
        RemoteAction.ADD,
        RemoteName.ORIGIN,
        SEPARATE_NOTES_REPOSITORY_URL,
    )
    identity = (
        GitOption.CONFIGURATION,
        f"{GitConfigurationKey.USER_NAME}=a",
        GitOption.CONFIGURATION,
        f"{GitConfigurationKey.USER_EMAIL}=a@b",
    )
    run_git(
        another,
        *identity,
        GitSubcommand.COMMIT,
        GitOption.QUIET,
        GitOption.ALLOW_EMPTY,
        GitOption.MESSAGE,
        "first",
    )
    worktree = add_linked_worktree(checkout=another, branch="linked")

    with start.start_this_process(checkout=worktree):
        read = [
            git_value(
                clone, GitSubcommand.REMOTE, RemoteAction.GET_URL, RemoteName.ORIGIN
            )
            for clone in (root, worktree)
        ]

    assert read == [FORK_REMOTE_URL, SEPARATE_NOTES_REPOSITORY_URL]


@pytest.fixture
def clone_that_followed_a_pointer(clone: Path) -> Path:
    """
    :param clone: The clone session start ran in.
    :return: The same clone, recording the notes repository origin's pointer named.
    """
    record = clone / ".git" / RepositoryStateLocation.NOTES_REPOSITORY_RECORD
    record.parent.mkdir(parents=True)
    TextFile(path=record).write(text=f"{SEPARATE_NOTES_REPOSITORY_URL}\n")
    return clone


# %% the personal-notes settings


def record_pointer(clone: Path, *, text: str) -> None:
    """
    :param clone: The clone session start ran in.
    :param text: What an earlier release recorded from the pointer, whatever it held.
    """
    record = clone / ".git" / RepositoryStateLocation.NOTES_REPOSITORY_RECORD
    record.parent.mkdir(parents=True)
    TextFile(path=record).write(text=f"{text}\n")


@pytest.mark.parametrize(
    "text", [AddressOfNoRepository.OPTION, AddressOfNoRepository.MISSING_REMOTE]
)
def test_a_recorded_text_that_names_no_repository_is_not_used(
    clone: Path, text: str
) -> None:
    """
    The notes stay on the default remote.
    """
    record_pointer(clone, text=text)

    resolved = PersonalNotesSetting.REMOTE.resolve(project_root=clone, environment={})

    assert resolved == PersonalNotesSetting.REMOTE.default


@pytest.mark.parametrize("form", AddressOnThisComputer)
def test_a_recorded_address_on_this_computer_is_not_used(
    clone: Path, form: AddressOnThisComputer
) -> None:
    """
    The notes stay on the default remote.
    """
    address = form.in_project(project_root=clone, relative_path=KEPT_NOTES_PATH)
    record_pointer(clone, text=address)

    resolved = PersonalNotesSetting.REMOTE.resolve(project_root=clone, environment={})

    assert resolved == PersonalNotesSetting.REMOTE.default


def test_a_recorded_name_of_a_remote_of_the_clone_is_used(clone: Path) -> None:
    """
    Whatever address the clone gives that remote.
    """
    remote_name = AddressOfNoRepository.MISSING_REMOTE
    run_git(
        clone,
        GitSubcommand.REMOTE,
        RemoteAction.ADD,
        remote_name,
        KEPT_NOTES_PATH.as_posix(),
    )
    record_pointer(clone, text=remote_name)

    resolved = PersonalNotesSetting.REMOTE.resolve(project_root=clone, environment={})

    assert resolved == remote_name


def test_git_config_outranks_the_environment(
    clone: Path,
) -> None:
    """
    The precedence the hooks apply - git config, then environment, then default.
    """
    run_git(
        clone,
        GitSubcommand.CONFIGURATION,
        PersonalNotesSetting.PATH.git_config_key,
        "configured/notes.md",
    )
    resolved = PersonalNotesSetting.PATH.resolve(
        project_root=clone,
        environment={
            PersonalNotesSetting.PATH.environment_variable: "environment/notes.md"
        },
    )
    assert resolved == "configured/notes.md"


@pytest.mark.parametrize("setting", PersonalNotesSetting)
def test_a_setting_may_hold_bytes_that_are_no_utf_8(
    clone: Path, setting: PersonalNotesSetting
) -> None:
    """
    Git takes any bytes, as in the path of a repository; each is kept.
    """
    section, _, key = setting.git_config_key.partition(".")
    with (clone / ".git" / "config").open("ab") as configuration:
        configuration.write(f"[{section}]\n{key} = ".encode() + b"caf\xe9\n")

    resolved = setting.resolve(project_root=clone, environment={})

    assert resolved == "caf\udce9"


def test_the_settings_are_the_ones_the_hooks_resolve() -> None:
    """
    Every key, variable and default named here is named by resolve-personal-notes-
    config.sh, which is what the hooks themselves read.
    """
    configuration = TextFile(path=RESOLVE_CONFIG_SCRIPT).read()
    missing = [
        value
        for setting in PersonalNotesSetting
        for value in (
            setting.git_config_key,
            setting.environment_variable,
            setting.default,
        )
        if value not in configuration
    ]
    assert missing == []


# %% the notes repository origin's pointer named


def test_the_remote_is_the_repository_origin_s_pointer_named(
    clone_that_followed_a_pointer: Path,
) -> None:
    """
    With no setting naming the remote, the package reads the one session start recorded.
    """
    resolved = PersonalNotesSetting.REMOTE.resolve(
        project_root=clone_that_followed_a_pointer, environment={}
    )
    assert resolved == SEPARATE_NOTES_REPOSITORY_URL


@NEEDS_SCRIPT_AS_EXECUTABLE
@pytest.mark.usefixtures("old_git")
def test_the_recorded_pointer_is_found_with_an_old_git(
    clone_that_followed_a_pointer: Path,
) -> None:
    """
    Missing it would read and save the notes on origin instead.
    """
    resolved = PersonalNotesSetting.REMOTE.resolve(
        project_root=clone_that_followed_a_pointer, environment={}
    )
    assert resolved == SEPARATE_NOTES_REPOSITORY_URL


def test_the_environment_outranks_the_pointer(
    clone_that_followed_a_pointer: Path,
) -> None:
    """
    An explicit variable wins over the recorded pointer.
    """
    resolved = PersonalNotesSetting.REMOTE.resolve(
        project_root=clone_that_followed_a_pointer,
        environment={PersonalNotesSetting.REMOTE.environment_variable: FORK_REMOTE_URL},
    )
    assert resolved == FORK_REMOTE_URL


def test_git_config_outranks_the_pointer(
    clone_that_followed_a_pointer: Path,
) -> None:
    """
    An explicit git config value wins over the recorded pointer.
    """
    run_git(
        clone_that_followed_a_pointer,
        GitSubcommand.CONFIGURATION,
        PersonalNotesSetting.REMOTE.git_config_key,
        FORK_REMOTE_URL,
    )
    resolved = PersonalNotesSetting.REMOTE.resolve(
        project_root=clone_that_followed_a_pointer, environment={}
    )
    assert resolved == FORK_REMOTE_URL


def test_a_clone_that_followed_no_pointer_keeps_its_notes_on_origin(
    clone: Path,
) -> None:
    """
    Without a setting or a recorded pointer, the notes stay on the default remote.
    """
    resolved = PersonalNotesSetting.REMOTE.resolve(project_root=clone, environment={})
    assert resolved == PersonalNotesSetting.REMOTE.default


def test_only_the_remote_follows_the_pointer(
    clone_that_followed_a_pointer: Path,
) -> None:
    """
    The pointer names a repository, never the branch or the file the notes are on.
    """
    resolved = PersonalNotesSetting.BRANCH.resolve(
        project_root=clone_that_followed_a_pointer, environment={}
    )
    assert resolved == PersonalNotesSetting.BRANCH.default
