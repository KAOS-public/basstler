"""
Tests for lending git ``gh``'s login for GitHub, so a push over HTTPS needs no setup.
"""

from __future__ import annotations

import os

import pytest

from basstler.git.commands import GitCommandRunner, TransientGitSetting
from basstler.github.login_lending import GitHubLoginLendingRunner
from basstler.github.repository import GitHubAddress

from basstler_testing.scratch_repository import ScratchRepository

# %% the credential helper git sees


def test_git_asks_gh_for_a_github_credential(scratch_repository: ScratchRepository):
    """
    A GitHub URL is answered by ``gh``'s login, without any global git configuration.
    """
    runner = GitHubLoginLendingRunner(working_directory=scratch_repository.project_root)

    helpers = runner.run(
        "config", "--get-urlmatch", "credential.helper", f"{GitHubAddress.WEB}/o/n.git"
    )

    assert helpers.splitlines()[-1] == runner.credential_helper


def test_git_asks_gh_only_for_github(scratch_repository: ScratchRepository):
    """
    ``gh``'s login is never offered to another host.
    """
    runner = GitHubLoginLendingRunner(working_directory=scratch_repository.project_root)

    helpers = runner.attempt(
        "config", "--get-urlmatch", "credential.helper", "https://example.com/o/n.git"
    )

    assert runner.credential_helper not in helpers.output.splitlines()


@pytest.mark.parametrize("configured_before", [0, 2])
def test_lending_keeps_configuration_the_caller_set(
    scratch_repository: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
    configured_before: int,
):
    """
    Configuration already passed to git through its environment stays in force.
    """
    settings = [
        TransientGitSetting(key=f"basstler.test{index}", value=str(index))
        for index in range(configured_before)
    ]
    for setting in settings:
        for name, value in setting.variables(environment=os.environ).items():
            monkeypatch.setenv(name, value)
    runner = GitHubLoginLendingRunner(working_directory=scratch_repository.project_root)

    kept = [runner.run("config", setting.key) for setting in settings]

    assert kept == [setting.value for setting in settings]


# %% what git prints


def test_git_prints_the_same_with_the_login_lent(scratch_repository: ScratchRepository):
    """
    A caller asking for git's output with its whitespace gets it.
    """
    runner = GitHubLoginLendingRunner(working_directory=scratch_repository.project_root)
    plain = GitCommandRunner(working_directory=scratch_repository.project_root)
    command = ("rev-parse", "--git-dir")

    assert [
        runner.attempt(*command, strip_output=strip).output for strip in (True, False)
    ] == [plain.attempt(*command, strip_output=strip).output for strip in (True, False)]
