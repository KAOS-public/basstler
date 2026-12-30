"""
Tests for :mod:`basstler_testing.fork_checkout`: copying a checkout instead of building
another.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from basstler.git.commands import GitCommandRunner
from basstler.git.environment import GitVariable
from basstler.git_configuration import GitConfigurationKey
from basstler.git_option import GitOption
from basstler.git_subcommand import (
    GitSubcommand,
    RemoteAction,
    RemoteSubcommand,
)
from basstler.text_file import TextFile
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.stack import RemoteName
from basstler_testing.fork_checkout import (
    UPSTREAM_BASE,
    ForkCheckout,
    GitFileNamingRemotes,
)


@pytest.fixture(autouse=True)
def settings_of_git_itself(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Git compares files as it does by default, not as the user's settings loosen it.
    """
    monkeypatch.setenv(GitVariable.GLOBAL_CONFIGURATION, os.devnull)


@pytest.fixture
def original(tmp_path: Path) -> ForkCheckout:
    """
    A checkout to copy.
    """
    return ForkCheckout.create(parent_directory=tmp_path / "original")


@pytest.fixture
def copy(original: ForkCheckout, tmp_path: Path) -> ForkCheckout:
    """
    The copy of :func:`original`.
    """
    return original.copy_into(parent_directory=tmp_path / "copy")


def test_git_maintains_none_of_the_repositories(
    original: ForkCheckout, monkeypatch: pytest.MonkeyPatch
):
    """
    Maintenance goes on in the background after a command ends, and would delete files
    while a copy is made.
    """
    monkeypatch.setenv(
        GitVariable.GLOBAL_CONFIGURATION,
        DatasetLocation.SIGNING_WITH_UPKEEP_GIT_SETTINGS.value.as_posix(),
    )

    assert [
        GitCommandRunner(working_directory=repository).run(
            GitSubcommand.CONFIGURATION,
            GitOption.GET,
            GitConfigurationKey.AUTOMATIC_MAINTENANCE,
        )
        for repository in (
            original.project_root,
            original.fork_path,
            original.upstream_path,
        )
    ] == ["false", "false", "false"]


def test_a_copys_remotes_are_its_own_repositories(copy: ForkCheckout):
    """
    The copy addresses the two bare repositories copied with it.
    """
    assert [
        copy.run_git(GitSubcommand.REMOTE, RemoteAction.GET_URL, remote)
        for remote in (RemoteName.ORIGIN, RemoteName.UPSTREAM)
    ] == [copy.fork_path.as_uri(), copy.upstream_path.as_uri()]


@pytest.mark.parametrize("name", GitFileNamingRemotes)
def test_nothing_in_a_copy_names_the_original(
    original: ForkCheckout, copy: ForkCheckout, name: GitFileNamingRemotes
):
    """
    Each file that names the remotes names the copy's.
    """
    text = TextFile(path=copy.project_root / ".git" / name).read()

    assert copy.project_root.parent.as_uri() in text
    assert original.project_root.parent.as_uri() not in text


def test_git_finds_a_copy_unchanged(copy: ForkCheckout):
    """
    The commands that never look past the index's record of each file agree.
    """
    assert copy.run_git("diff-files") == ""


def test_publishing_from_a_copy_leaves_the_original_as_it_was(
    original: ForkCheckout, copy: ForkCheckout
):
    """
    Every test may push and commit in its own copy.
    """
    published = original.run_git(RemoteSubcommand.LIST_REMOTE, RemoteName.ORIGIN)

    commit = copy.branch_from(name="a-branch", start_point=UPSTREAM_BASE)

    assert str(commit) in copy.run_git(RemoteSubcommand.LIST_REMOTE, RemoteName.ORIGIN)
    assert (
        original.run_git(RemoteSubcommand.LIST_REMOTE, RemoteName.ORIGIN) == published
    )
