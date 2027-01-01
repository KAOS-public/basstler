"""
Tests for ``scripts/review-triage.sh``: how it reads the pull request it is given and
prepares the clone basstler reads that pull request from.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path

import pytest

from basstler.bash import LocatedProgram
from basstler.environment import GitHubCredentialVariable
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.environment import GitVariable
from basstler.git.revision import UnresolvedRevision
from basstler.git_configuration import GitConfigurationKey
from basstler.git_option import GitOption
from basstler.git_subcommand import GitSubcommand, RemoteAction
from basstler.github.basstler_project import BasstlerProject
from basstler.locations import PathEnumeration, WorkspaceLocation
from basstler.regular_expression import (
    CharacterClass,
    CharacterRange,
    CharacterSet,
    RegularExpression,
)
from basstler.repository_address import NetworkScheme
from basstler_testing.constants.environment import (
    FileMode,
    RecordingPythonStubVariable,
    RecordingUvStubVariable,
    ReviewTriageScriptVariable,
    SearchPathVariable,
)
from basstler_testing.constants.paths import DatasetLocation, RepositoryLocation
from basstler_testing.constants.stack import RemoteName
from basstler_testing.executable_stubs import ExecutableStubDirectory
from basstler_testing.scratch_repository import ScratchRepository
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
                LocatedProgram.GIT,
                GitOption.DIRECTORY,
                str(self.clone(repository=repository)),
                GitSubcommand.REMOTE,
                RemoteAction.GET_URL,
                RemoteName.ORIGIN,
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


# %% where it installs basstler from


def test_every_address_of_basstler_the_script_gives_is_its_current_one():
    """
    The one it installs from by default, and those its header tells a user.
    """
    name_character = CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "-")
    basstler_in_an_account = RegularExpression.sequence(
        RegularExpression.negative_lookbehind(
            piece=CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "-", ".", "$")
        ),
        CharacterSet.any_of(CharacterRange.ASCII_ALPHANUMERIC, "-").one_or_more(),
        "/",
        BasstlerProject.name,
        RegularExpression.negative_lookahead(piece=name_character),
    )
    script = TextFile(path=RepositoryLocation.REVIEW_TRIAGE_SCRIPT).read()

    assert set(basstler_in_an_account.compiled().findall(script)) == {
        BasstlerProject.repository.full_name
    }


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
    subprocess.run(
        [
            LocatedProgram.GIT,
            GitOption.DIRECTORY,
            str(clone),
            GitSubcommand.INITIALIZE,
            GitOption.QUIET,
        ],
        check=True,
    )
    subprocess.run(
        [
            LocatedProgram.GIT,
            GitOption.DIRECTORY,
            str(clone),
            GitSubcommand.REMOTE,
            RemoteAction.ADD,
            RemoteName.ORIGIN,
            "https://example.com/x",
        ],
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
        GitSubcommand.CONFIGURATION,
        GitOption.FILE,
        user_configuration.as_posix(),
        GitConfigurationKey.CREDENTIAL_HELPER,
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


# %% installing basstler from its workspace


class BasstlerWorkspaceFile(PathEnumeration):
    """
    Files of the workspace basstler is installed from, relative to its root.
    """

    PROJECT = WorkspaceLocation.PACKAGES / "basstler" / WorkspaceLocation.METADATA
    """
    The basstler distribution's project file.
    """

    MODULE = (
        WorkspaceLocation.PACKAGES
        / "basstler"
        / WorkspaceLocation.PACKAGE_SOURCE
        / "module.py"
    )
    """
    A module of the basstler distribution, changed without its project file.
    """


class UvArgument(StrEnum):
    """
    The arguments of ``uv`` more than one test reads.
    """

    SYNC = "sync"
    """
    Install a workspace's distributions.
    """

    REINSTALL = "--reinstall"
    """
    Replace the distributions installed already.
    """


@dataclass(frozen=True, kw_only=True)
class BasstlerSource:
    """
    A basstler repository to install from, and a ``uv`` recording what it installs.
    """

    repository: ScratchRepository
    """
    The repository the script installs from.
    """

    commit: GitCommit
    """
    The commit installed.
    """

    stubs: ExecutableStubDirectory
    """
    The directory holding the ``uv`` stand-in.
    """

    uv_log: Path
    """
    The file the ``uv`` stand-in records its arguments in.
    """

    def commit_module_change(self) -> BasstlerSource:
        """
        :return: This source at a new commit changing a module but no project file.
        """
        self.repository.write(
            relative_path=BasstlerWorkspaceFile.MODULE, content="CHANGED = True\n"
        )
        self.repository.commit_everything(message="Change a module")
        return replace(self, commit=self.repository_head(repository=self.repository))

    @staticmethod
    def repository_head(*, repository: ScratchRepository) -> GitCommit:
        """
        :param repository: The repository to read.
        :return: The commit it has checked out.
        """
        return repository.git.commit_at(revision=UnresolvedRevision.head)

    def synced_arguments(self) -> list[list[str]]:
        """
        :return: The arguments of each ``uv sync`` so far.
        """
        syncs: list[list[str]] = []
        for argument in TextFile(path=self.uv_log).read().splitlines():
            if argument == UvArgument.SYNC:
                syncs.append([])
            syncs[-1].append(argument)
        return syncs

    def run(self, *, home: Path) -> subprocess.CompletedProcess[str]:
        """
        :param home: The script's home.
        :return: The script, run on a pull request, once finished.
        """
        return BashScriptRunner(
            project_root=home.parent,
            script_path=RepositoryLocation.REVIEW_TRIAGE_SCRIPT,
        ).run(
            TriagedPullRequest.REPOSITORY,
            TriagedPullRequest.NUMBER,
            **{
                ReviewTriageScriptVariable.HOME: home.as_posix(),
                ReviewTriageScriptVariable.REFERENCE: self.commit.object_hash,
                ReviewTriageScriptVariable.SOURCE_REPOSITORY: (
                    self.repository.project_root.as_posix()
                ),
                ReviewTriageScriptVariable.GIT_PROTOCOL: NetworkScheme.HTTPS,
                RecordingUvStubVariable.CALL_LOG: self.uv_log.as_posix(),
                RecordingUvStubVariable.PYTHON: (
                    DatasetLocation.RECORDING_PYTHON_STUB.as_posix()
                ),
                RecordingPythonStubVariable.CALL_LOG: (
                    self.uv_log.with_name("python-calls.log").as_posix()
                ),
                SearchPathVariable.EXECUTABLE_SEARCH_PATH: (
                    self.stubs.ahead_of_inherited_path()
                ),
            },
        )


@pytest.fixture
def basstler_source(
    scratch_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
) -> BasstlerSource:
    """
    :param scratch_repository: The repository made into a basstler workspace.
    :param stub_bin: The directory the ``uv`` stand-in is put in.
    :param tmp_path: pytest's per-test directory.
    :return: A basstler workspace of one commit, and a ``uv`` installing nothing.
    """
    scratch_repository.write(
        relative_path=BasstlerWorkspaceFile.PROJECT,
        content='[project]\nname = "basstler"\n',
    )
    scratch_repository.commit_everything(message="Add the basstler distribution")
    stub_bin.install(executable_name="uv", stub_name="recording_uv")
    return BasstlerSource(
        repository=scratch_repository,
        commit=BasstlerSource.repository_head(repository=scratch_repository),
        stubs=stub_bin,
        uv_log=tmp_path / "uv-calls.log",
    )


def test_basstler_is_installed_from_a_clone_of_its_workspace(
    basstler_source: BasstlerSource, tmp_path: Path
) -> None:
    """
    The basstler distribution is synced from a clone of the commit asked for, with the
    versions the workspace's lock pins, into the script's own environment.
    """
    home = tmp_path / "home"

    completed = basstler_source.run(home=home)

    assert completed.returncode == 0, completed.stderr
    ((*arguments, project),) = basstler_source.synced_arguments()
    assert arguments == [
        UvArgument.SYNC,
        "--quiet",
        "--frozen",
        "--package",
        "basstler",
        "--no-dev",
        "--no-editable",
        UvArgument.REINSTALL,
        "--project",
    ]
    assert Path(project) == home / "basstler"


def test_the_clone_installed_from_holds_the_commit_asked_for(
    basstler_source: BasstlerSource, tmp_path: Path
) -> None:
    """
    The workspace is checked out at the commit installed, beside the environment.
    """
    home = tmp_path / "home"

    completed = basstler_source.run(home=home)

    assert completed.returncode == 0, completed.stderr
    clone = GitCommandRunner(working_directory=home / "basstler")
    assert clone.commit_at(revision=UnresolvedRevision.head) == basstler_source.commit
    assert (home / "basstler" / BasstlerWorkspaceFile.PROJECT).is_file()


def test_a_second_run_at_the_same_commit_installs_nothing(
    basstler_source: BasstlerSource, tmp_path: Path
) -> None:
    """
    The environment is installed once per commit and reused by every later run.
    """
    home = tmp_path / "home"
    basstler_source.run(home=home)

    completed = basstler_source.run(home=home)

    assert completed.returncode == 0, completed.stderr
    assert len(basstler_source.synced_arguments()) == 1


def test_a_run_at_a_new_commit_reinstalls_what_it_changed(
    basstler_source: BasstlerSource, tmp_path: Path
) -> None:
    """
    A commit changing modules but no project file still replaces the installed ones.
    """
    home = tmp_path / "home"
    basstler_source.run(home=home)
    changed = basstler_source.commit_module_change()

    completed = changed.run(home=home)

    assert completed.returncode == 0, completed.stderr
    _, second_sync = changed.synced_arguments()
    assert UvArgument.REINSTALL in second_sync
