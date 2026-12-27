"""
Tests for ``scripts/review-triage.sh``: how it reads the pull request it is given and
prepares the clone basstler reads that pull request from.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import pytest

from basstler.environment import GitHubCredentialVariable
from basstler.git.commands import GitCommandRunner
from basstler.git.environment import GitVariable
from basstler.repository_address import NetworkScheme
from basstler_testing.constants.environment import (
    FileMode,
    RecordingPythonStubVariable,
    ReviewTriageScriptVariable,
)
from basstler_testing.constants.paths import DatasetLocation, RepositoryLocation
from basstler_testing.script_runner import BashScriptRunner
from basstler.text_file import TextFile

# %% an installed triage


class BasstlerCommit(StrEnum):
    """
    The basstler commits the script is pinned to.
    """

    PINNED = "0123456789abcdef0123456789abcdef01234567"
    """
    A basstler commit, given in full so the script looks nothing up.
    """


class TriagedPullRequest(StrEnum):
    """
    The pull request under test, as the script is given it.
    """

    REPOSITORY = "owner/name"
    """
    The repository the pull request is opened on.
    """

    NUMBER = "12"
    """
    The number of the pull request.
    """


class ReviewTriageScriptOption(StrEnum):
    """
    The options of ``scripts/review-triage.sh``.
    """

    MARK_VIEWED = "--mark-viewed"
    """
    Also mark the mechanical files viewed.
    """

    VERBOSE = "--verbose"
    """
    Also print basstler's installation and the whole triage.
    """


class MarkViewedOption(StrEnum):
    """
    The options of ``basstler review-triage mark-viewed`` the script passes on.
    """

    SUMMARY_ONLY = "--summary-only"
    """
    Print only the triage's summary.
    """


@dataclass(frozen=True, kw_only=True)
class InstalledTriage:
    """
    The script's home with basstler installed at :attr:`BasstlerCommit.PINNED`, its
    interpreter replaced by one recording what it is asked to run.
    """

    home: Path
    """
    The directory the script keeps its environment and clones in.
    """

    call_log: Path
    """
    The file the interpreter records its arguments in.
    """

    @classmethod
    def create(cls, *, parent: Path) -> InstalledTriage:
        """
        :param parent: Where to create the home, typically pytest's ``tmp_path``.
        :return: A home whose environment the script takes as installed.
        """
        environment = parent / "home" / "environment"
        interpreter = environment / "bin" / "python"
        interpreter.parent.mkdir(parents=True)
        shutil.copy(DatasetLocation.RECORDING_PYTHON_STUB, interpreter)
        interpreter.chmod(FileMode.EXECUTABLE)
        TextFile(path=environment / ".basstler-commit").write(
            text=f"{BasstlerCommit.PINNED}\n"
        )
        return cls(home=environment.parent, call_log=parent / "python-calls.log")

    def run(
        self, *arguments: str, git_protocol: NetworkScheme = NetworkScheme.HTTPS
    ) -> subprocess.CompletedProcess[str]:
        """
        :param arguments: The script's arguments.
        :param git_protocol: How git is to reach the repository, given so that the
            machine's own ``gh`` configuration does not decide it.
        :return: The finished script.
        """
        return BashScriptRunner(
            project_root=self.home.parent,
            script_path=RepositoryLocation.REVIEW_TRIAGE_SCRIPT,
        ).run(
            *arguments,
            **{
                ReviewTriageScriptVariable.HOME: str(self.home),
                ReviewTriageScriptVariable.REFERENCE: BasstlerCommit.PINNED,
                ReviewTriageScriptVariable.GIT_PROTOCOL: git_protocol,
                RecordingPythonStubVariable.CALL_LOG: str(self.call_log),
            },
        )

    def recorded_arguments(self) -> list[str]:
        """
        :return: The arguments the interpreter was given, across every run so far.
        """
        return TextFile(path=self.call_log).read().splitlines()

    def clone(self, *, repository: str) -> Path:
        """
        :param repository: A repository as ``owner/name``.
        :return: The script's clone of it.
        """
        return self.home / "repositories" / repository

    def origin_url(self, *, repository: str) -> str:
        """
        :param repository: A repository as ``owner/name``.
        :return: The URL of the ``origin`` remote of the script's clone of it.
        """
        return subprocess.run(
            [
                "git",
                "-C",
                str(self.clone(repository=repository)),
                "remote",
                "get-url",
                "origin",
            ],
            capture_output=True,
            encoding="utf-8",
            check=True,
        ).stdout.strip()


@pytest.fixture
def installed_triage(tmp_path: Path) -> InstalledTriage:
    """
    :param tmp_path: pytest's per-test directory.
    :return: A home with basstler taken as installed.
    """
    return InstalledTriage.create(parent=tmp_path)


# %% naming the pull request


@pytest.mark.parametrize(
    "pull_request",
    [
        f"https://github.com/{TriagedPullRequest.REPOSITORY}/pull/{TriagedPullRequest.NUMBER}",
        f"https://github.com/{TriagedPullRequest.REPOSITORY}/pull/{TriagedPullRequest.NUMBER}/files",
        f"{TriagedPullRequest.REPOSITORY}#{TriagedPullRequest.NUMBER}",
    ],
)
def test_a_single_argument_naming_the_pull_request_triages_it(
    tmp_path: Path, pull_request: str
) -> None:
    """
    A pull request URL or ``owner/name#number`` runs the same as repository and number.
    """
    by_repository_and_number = InstalledTriage.create(parent=tmp_path / "separate")
    by_repository_and_number.run(
        TriagedPullRequest.REPOSITORY,
        TriagedPullRequest.NUMBER,
        ReviewTriageScriptOption.MARK_VIEWED,
    )
    by_single_argument = InstalledTriage.create(parent=tmp_path / "single")

    completed = by_single_argument.run(
        pull_request, ReviewTriageScriptOption.MARK_VIEWED
    )

    assert completed.returncode == 0, completed.stderr
    assert (
        by_single_argument.recorded_arguments()
        == by_repository_and_number.recorded_arguments()
    )


def test_a_repository_without_a_number_asks_for_its_open_pull_requests(
    installed_triage: InstalledTriage,
) -> None:
    """
    A repository alone has basstler list its open pull requests.
    """
    completed = installed_triage.run(TriagedPullRequest.REPOSITORY)

    assert completed.returncode == 0, completed.stderr
    assert installed_triage.recorded_arguments() == ["-", TriagedPullRequest.REPOSITORY]


# %% how much is printed


def test_marking_viewed_prints_only_the_summary_by_default(
    installed_triage: InstalledTriage,
) -> None:
    """
    Marking files viewed passes on :attr:`MarkViewedOption.SUMMARY_ONLY`.
    """
    completed = installed_triage.run(
        TriagedPullRequest.REPOSITORY,
        TriagedPullRequest.NUMBER,
        ReviewTriageScriptOption.MARK_VIEWED,
    )

    assert completed.returncode == 0, completed.stderr
    assert MarkViewedOption.SUMMARY_ONLY in installed_triage.recorded_arguments()


def test_marking_viewed_verbosely_prints_the_whole_triage(
    installed_triage: InstalledTriage,
) -> None:
    """
    Marking files viewed verbosely prints the whole triage.
    """
    completed = installed_triage.run(
        TriagedPullRequest.REPOSITORY,
        TriagedPullRequest.NUMBER,
        ReviewTriageScriptOption.MARK_VIEWED,
        ReviewTriageScriptOption.VERBOSE,
    )

    assert completed.returncode == 0, completed.stderr
    assert MarkViewedOption.SUMMARY_ONLY not in installed_triage.recorded_arguments()


def test_a_report_is_printed_whole_without_verbose(
    installed_triage: InstalledTriage,
) -> None:
    """
    A report without marking files viewed is printed whole.
    """
    completed = installed_triage.run(
        TriagedPullRequest.REPOSITORY, TriagedPullRequest.NUMBER
    )

    assert completed.returncode == 0, completed.stderr
    assert MarkViewedOption.SUMMARY_ONLY not in installed_triage.recorded_arguments()


# %% the clone's origin


def test_the_clone_names_the_repository_as_its_origin(
    installed_triage: InstalledTriage,
) -> None:
    """
    A fresh clone's ``origin`` is the repository's GitHub URL.
    """
    completed = installed_triage.run(
        TriagedPullRequest.REPOSITORY, TriagedPullRequest.NUMBER
    )

    assert completed.returncode == 0, completed.stderr
    assert installed_triage.origin_url(repository=TriagedPullRequest.REPOSITORY) == (
        f"https://github.com/{TriagedPullRequest.REPOSITORY}.git"
    )


def test_a_clone_with_another_origin_is_pointed_at_the_repository(
    installed_triage: InstalledTriage,
) -> None:
    """
    An existing clone with another ``origin`` is pointed at the repository.
    """
    clone = installed_triage.clone(repository=TriagedPullRequest.REPOSITORY)
    clone.mkdir(parents=True)
    subprocess.run(["git", "-C", str(clone), "init", "--quiet"], check=True)
    subprocess.run(
        ["git", "-C", str(clone), "remote", "add", "origin", "https://example.com/x"],
        check=True,
    )

    completed = installed_triage.run(
        TriagedPullRequest.REPOSITORY, TriagedPullRequest.NUMBER
    )

    assert completed.returncode == 0, completed.stderr
    assert installed_triage.origin_url(repository=TriagedPullRequest.REPOSITORY) == (
        f"https://github.com/{TriagedPullRequest.REPOSITORY}.git"
    )


def test_the_clone_reaches_the_repository_over_ssh_when_asked_to(
    installed_triage: InstalledTriage,
) -> None:
    """
    With the SSH protocol, a clone's ``origin`` is the repository's SSH address.
    """
    completed = installed_triage.run(
        TriagedPullRequest.REPOSITORY,
        TriagedPullRequest.NUMBER,
        git_protocol=NetworkScheme.SSH,
    )

    assert completed.returncode == 0, completed.stderr
    assert installed_triage.origin_url(repository=TriagedPullRequest.REPOSITORY) == (
        f"git@github.com:{TriagedPullRequest.REPOSITORY}.git"
    )


def test_an_unknown_protocol_is_refused(installed_triage: InstalledTriage) -> None:
    """
    A protocol that is neither SSH nor HTTPS stops the script before the triage.
    """
    completed = installed_triage.run(
        TriagedPullRequest.REPOSITORY,
        TriagedPullRequest.NUMBER,
        git_protocol=NetworkScheme.GIT,
    )

    assert completed.returncode == 1
    assert not installed_triage.call_log.exists()


# %% the clone's credential


def test_git_answers_github_with_the_token_of_the_api_calls(
    installed_triage: InstalledTriage, tmp_path: Path
) -> None:
    """
    Git in the clone, prepared twice, gets the GitHub token from the environment, also
    where the user's own git configuration names another credential helper.
    """
    token = "token-of-the-api-calls"
    for _ in range(2):
        completed = installed_triage.run(
            TriagedPullRequest.REPOSITORY, TriagedPullRequest.NUMBER
        )
        assert completed.returncode == 0, completed.stderr
    git = GitCommandRunner(
        working_directory=installed_triage.clone(
            repository=TriagedPullRequest.REPOSITORY
        )
    )
    user_configuration = tmp_path / "user.gitconfig"
    git.run(
        "config",
        "--file",
        user_configuration.as_posix(),
        "credential.helper",
        "!echo username=someone; echo password=of-another-helper; :",
    )

    credential = git.attempt(
        "credential",
        "fill",
        environment={
            GitHubCredentialVariable.GH_TOKEN: token,
            GitVariable.GLOBAL_CONFIGURATION: user_configuration.as_posix(),
        },
        standard_input="protocol=https\nhost=github.com\n\n",
    )

    assert credential.succeeded
    assert f"password={token}" in credential.output.splitlines()
