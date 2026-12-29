"""
Tests for lending git ``gh``'s login for GitHub, so a push over HTTPS needs no setup.
"""

from __future__ import annotations

import pytest

from basstler.git.commands import GitCommandRunner
from basstler.git.environment import GitVariable
from basstler.git_vocabulary.configuration import GitConfigurationKey
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand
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
        GitSubcommand.CONFIGURATION,
        GitOption.GET_FOR_ADDRESS,
        GitConfigurationKey.CREDENTIAL_HELPER,
        f"{GitHubAddress.WEB}/o/n.git",
    )

    assert helpers.splitlines()[-1] == runner.credential_helper


def test_git_asks_gh_only_for_github(scratch_repository: ScratchRepository):
    """
    ``gh``'s login is never offered to another host.
    """
    runner = GitHubLoginLendingRunner(working_directory=scratch_repository.project_root)

    helpers = runner.attempt(
        GitSubcommand.CONFIGURATION,
        GitOption.GET_FOR_ADDRESS,
        GitConfigurationKey.CREDENTIAL_HELPER,
        "https://example.com/o/n.git",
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
    monkeypatch.setenv(GitVariable.CONFIGURATION_COUNT, str(configured_before))
    for index in range(configured_before):
        monkeypatch.setenv(
            f"{GitVariable.CONFIGURATION_KEY_PREFIX}{index}", f"basstler.test{index}"
        )
        monkeypatch.setenv(
            f"{GitVariable.CONFIGURATION_VALUE_PREFIX}{index}", str(index)
        )
    runner = GitHubLoginLendingRunner(working_directory=scratch_repository.project_root)

    kept = [
        runner.run(GitSubcommand.CONFIGURATION, f"basstler.test{index}")
        for index in range(configured_before)
    ]

    assert kept == [str(index) for index in range(configured_before)]


# %% what git prints


def test_git_prints_the_same_with_the_login_lent(scratch_repository: ScratchRepository):
    """
    A caller asking for git's output with its whitespace gets it.
    """
    runner = GitHubLoginLendingRunner(working_directory=scratch_repository.project_root)
    plain = GitCommandRunner(working_directory=scratch_repository.project_root)
    command = (GitSubcommand.REVISION_PARSE, GitOption.GIT_DIRECTORY)

    assert [
        runner.attempt(*command, strip_output=strip).output for strip in (True, False)
    ] == [plain.attempt(*command, strip_output=strip).output for strip in (True, False)]
