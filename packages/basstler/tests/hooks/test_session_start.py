"""
Integration tests for session-start.sh's summary report: which situation a branch with
no plan item is in, check-setup.sh's verdict, and installing the package's dependencies.
A local bare repository stands in for the personal-notes remote.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from importlib.metadata import version
from pathlib import Path

import pytest

from basstler.bash import Bash
from basstler.directory_tree import DirectoryTree
from basstler.environment import PythonVariable, UserDirectoryVariable
from basstler.git.commands import GitCommandFailed, GitCommandRunner
from basstler.git.environment import GitVariable
from basstler.git_option import GitOption
from basstler.git_reference import (
    ReferenceNamespace,
    RevisionSuffix,
    SymbolicReference,
)
from basstler.git_subcommand import (
    GitSubcommand,
    RemoteSubcommand,
    WorktreeAction,
)
from basstler.github.release_version import ReleaseVersion
from basstler.github.repository import Repository
from basstler.locations import (
    BasstlerVariable,
    PackageLocation,
    PluginLocation,
    ProjectLocation,
    RepositoryStateLocation,
)
from basstler.plan_site.locations import SiteWorkflowLocation, SiteProjectLocation
from basstler.setup.locations import SetupPluginLocation
from basstler.plan.locations import PlanPluginLocation
from basstler.plan_site.environment import SiteBasstlerVariable
from basstler.personal_notes import access, git_identity, session_notes
from basstler.personal_notes.session_start_steps import CitedNamesCheck
import basstler.document_references
import basstler.github
import basstler.playbook.session_start
import basstler.upstream_reviews.action
import basstler_testing
from basstler.plan.merged_items.every_plan import (
    MergedItemsCommand,
    MergedItemsSummary,
)
from basstler.plan.model import ItemStatus, ManifestKey, PlanDocument, PlanManifest
from basstler.plan_site import site_repository
from basstler.plan_site.local_commands import ServeSettings
from basstler.plan_site.session_page import SessionPageLine
from basstler.plan_site.session_start_steps import (
    LocalServiceUpdate,
    MergeWorkflowCleanup,
    SiteAccessCheck,
    SiteWorkflowUpdate,
)
from basstler.plan_site.user_service import SystemdUserService
from basstler.playbook.exceptions import PlaybookNotDeclared
from basstler.package_map import Distribution
from basstler.network_timeout import NETWORK_TIMEOUT
from basstler.playbook.playbook import PlaybookFile, PlaybookFileVariable
from basstler.playbook.session_start import NOT_CHECKED_PREFIX, SummaryRow
from basstler.setup.package_steps import (
    AbandonedEnvironmentRemoval,
    ReleaseComparison,
)
from basstler.setup.report import CheckStatus, SetupCheckName
from basstler.setup.session_start_steps import SetupVerdict
from basstler.shell_configuration import (
    PersonalNotesSetting,
    ShellConfigurationFunction,
)
from basstler.text_file import TextFile
from basstler_testing.constants.environment import (
    ColourVariable,
    ConfigurationVariable,
    FileMode,
    InterpreterStubVariable,
    ServiceControllerStubVariable,
    PullRequestStubVariable,
    SessionStartStepVariable,
    ScrubbedEnvironmentPrefix,
    SearchPathVariable,
)
from basstler_testing.constants.notes import (
    AddressOfNoRepository,
    ClaudeLocalSection,
    RepositoryAddressSample,
    ScratchBranch,
)
from basstler_testing.constants.paths import (
    DatasetLocation,
    PlaybookSnippet,
    PersonalNotesPath,
    RepositoryLocation,
)
from basstler_testing.executable_stubs import (
    NEEDS_SCRIPT_AS_EXECUTABLE,
    ExecutableStubDirectory,
    path_hiding_executables,
)
from basstler_testing.hooks.session_start_summary import (
    SummaryLine,
    SummaryMessage,
    summary_message,
    summary_value,
)
from basstler_testing.installed_release import write_installed_release
from basstler_testing.plan_dataset import LandedItemsPlan
from basstler_testing.plugin_manifest import PluginManifest
from basstler_testing.project_declaration import ProjectDeclaration
from basstler_testing.scratch_repository import (
    SCRATCH_IDENTITY,
    IdentitySample,
    ScratchRepository,
    initialize_bare_repository,
    write_interpreter_wrapper,
)
from basstler_testing.script_runner import configuration_value
from basstler_testing.session_start_steps import Check, FileCheck
from basstler_testing.checkout_state import CheckoutState
from basstler_testing.started_by_git import GitStart, add_linked_worktree

from ..bash_path import BashPath
from .test_git_identity_sync import COLLEAGUE_IDENTITY, COLLEAGUE_IDENTITY_PATH


class StubVariable(StrEnum):
    """
    The environment variables the stubs under ``dataset/stubs`` read.
    """

    PIP_CALL_LOG = "STUB_PIP_CALL_LOG"
    """
    The file the ``pip`` stub appends each invocation to.
    """

    PIP_STATUS = "STUB_PIP_STATUS"
    """
    The exit status the ``pip`` stub reports.
    """

    PIP_INSTALLED_UV = "STUB_PIP_INSTALLED_UV"
    """
    The script a ``uv`` installed by the ``pip`` stub runs.
    """

    UV_CALL_LOG = "STUB_UV_CALL_LOG"
    """
    The file the ``uv`` stub appends each invocation to.
    """

    UV_STATUS = "STUB_UV_STATUS"
    UV_PIP_STATUS = "STUB_UV_PIP_STATUS"
    UV_PIP_BREAKS_ENVIRONMENT = "STUB_UV_PIP_BREAKS_ENVIRONMENT"
    """
    The exit status the ``uv`` stub reports.
    """

    UV_PYTHON = "STUB_UV_PYTHON"
    """
    The interpreter an environment the ``uv`` stub creates runs.
    """

    UV_WATCHED_FILE = "STUB_UV_WATCHED_FILE"
    """
    A file the ``uv`` stub copies, as it is while the stub runs.
    """

    UV_WATCHED_FILE_COPY = "STUB_UV_WATCHED_FILE_COPY"
    """
    Where the ``uv`` stub copies :attr:`UV_WATCHED_FILE` to.
    """

    UV_WORKSPACE_CHANGES = "STUB_UV_WORKSPACE_CHANGES"
    """
    Where the ``uv`` stub writes what git finds changed in the workspace it installs.
    """

    UV_ENVIRONMENT_INTERPRETER = "STUB_UV_ENVIRONMENT_INTERPRETER"
    """
    Where, inside an environment the ``uv`` stub creates, it writes the interpreter.
    """


class EnvironmentInterpreterLayout(StrEnum):
    """
    Where a virtual environment keeps its interpreter, relative to the environment, on
    each platform that lays it out differently.
    """

    POSIX = "bin/python"
    """
    Every platform but Windows.
    """

    WINDOWS = "Scripts/python.exe"
    """
    Windows.
    """


class PackageManager(StrEnum):
    """
    The executables the session start installs packages with, each named as it is on
    ``PATH`` and as its stub is under ``dataset/stubs``.
    """

    PIP = "pip"
    """
    The package installer every interpreter ships, which installs ``uv`` where there is
    none.
    """

    UV = "uv"
    """
    The package manager that also creates environments and fetches interpreters.
    """


PLAN_MANIFEST = TextFile(path=DatasetLocation.DIRECTORY / "plan.yaml").read()

PLAN_MANIFEST_WITH_TRACKING_ISSUE = TextFile(
    path=DatasetLocation.DIRECTORY / "plan-with-tracking-issue.yaml"
).read()

TRACKING_ISSUE = "55"

PLAN_IDENTIFIER = "test-plan"


MANIFEST_PATH = ProjectLocation.PLANS / PLAN_IDENTIFIER / "plan.yaml"


def branch_index(plan_identifier_by_branch: Mapping[str, str]) -> str:
    """
    Build a branch index mapping each branch to the plan that tracks it.

    :param plan_identifier_by_branch: Plan ids, keyed by the branch each one tracks.
    :return: The index's tab-separated content.
    """
    return "".join(
        f"{branch}\t{plan_identifier}\n"
        for branch, plan_identifier in plan_identifier_by_branch.items()
    )


# %% the scratch layout


@pytest.fixture
def session_start_repository(
    scratch_repository: ScratchRepository,
) -> ScratchRepository:
    """
    A scratch repository carrying the real session-start.sh and everything else a set up
    clone has, with nothing published to the notes remote yet, and a stand-in for
    :mod:`basstler.plan.merged_items`'s command that finds no pull request merged.

    :param scratch_repository: The initialized scratch repository and notes remote.
    :return: The same repository, ready to publish a notes branch and run the hook.
    """
    scratch_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        PluginLocation.SESSION_START_MESSAGES_SCRIPT.name,
        PluginLocation.SESSION_START_SCRIPT.name,
        PluginLocation.SESSION_RULES.name,
        SetupPluginLocation.SETUP_CHECK_SCRIPT.name,
        PlanPluginLocation.PLAN_SAVING_SCRIPT.name,
    )
    scratch_repository.install_package()
    scratch_repository.replace_package_module(
        module=basstler.github, stand_in=DatasetLocation.PULL_REQUEST_SOURCE_RECORDING
    )
    scratch_repository.install_package_environment()
    scratch_repository.write_setup_prerequisites()
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.resolve_notes_remote_to()
    return scratch_repository


def run_session_start(
    repository: ScratchRepository, environment: Mapping[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    """
    Run the scratch layout's session-start.sh.

    :param repository: A fixture-built scratch repository.
    :param environment: Variables to set for this run.
    :return: The finished subprocess.
    """
    return repository.run_hook_script(
        **(environment or {}), script_name=PluginLocation.SESSION_START_SCRIPT.name
    )


def declare_playbook(
    repository: ScratchRepository, playbook_directory: PlaybookSnippet
) -> None:
    """
    Give the project the playbook module in *playbook_directory*.

    :param repository: The fixture-built scratch repository.
    :param playbook_directory: The snippet whose playbook module the project declares.
    """
    TextFile(path=repository.project_root / ProjectLocation.PLAYBOOK).write(
        text=TextFile(path=playbook_directory / ProjectLocation.PLAYBOOK).read()
    )


def publish_notes(
    repository: ScratchRepository, files: Mapping[str, str] | None = None
) -> None:
    """
    Publish everything a set up notes branch carries, plus *files*, with this
    repository's own git identity recorded.

    :param repository: The fixture-built scratch repository.
    :param files: Extra file contents, keyed by path relative to the project root.
    """
    repository.publish_notes_branch(
        files={
            ProjectLocation.PERSONAL_NOTES_DOCUMENT: "personal notes\n",
            ProjectLocation.GIT_IDENTITY: SCRATCH_IDENTITY.to_git_config_file(),
            **(files or {}),
        }
    )


def publish_and_run(
    repository: ScratchRepository,
    notes_branch_files: Mapping[str, str] | None = None,
    environment: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """
    Publish the notes with :func:`publish_notes`, then run session-start.sh against
    them.

    :param repository: The fixture-built scratch repository.
    :param notes_branch_files: Extra file contents, keyed by path relative to the
        project root.
    :param environment: Variables to set for the hook's run.
    :return: The finished session-start.sh process.
    """
    publish_notes(repository, notes_branch_files)
    return run_session_start(repository, environment)


# %% a project that has never held anything of Claude Code's


def test_runs_in_a_project_with_no_claude_code_directory(
    session_start_repository: ScratchRepository,
):
    """
    The plugin lives outside the project, so nothing guarantees the project has a
    ``.claude`` directory for the hook's own records - it makes one.
    """
    session_start_repository.publish_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES_DOCUMENT: "personal notes\n"}
    )
    DirectoryTree(
        root=session_start_repository.project_root
        / ProjectLocation.CLAUDE_CODE_DIRECTORY
    ).remove()

    result = run_session_start(session_start_repository)

    assert result.returncode == 0, result.stderr
    assert (
        session_start_repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
    ).exists()


# %% a git older than some of its options


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_session_start_says_the_same_with_an_old_git(
    session_start_repository: ScratchRepository, request: pytest.FixtureRequest
):
    """
    With git 2.30, as on Debian 11, the notes are loaded and every line is there.
    """
    publish_and_run(session_start_repository)
    with_a_newer_git = run_session_start(session_start_repository)
    request.getfixturevalue("old_git")

    with_an_old_git = run_session_start(session_start_repository)

    assert (with_an_old_git.returncode, with_an_old_git.stdout) == (
        with_a_newer_git.returncode,
        with_a_newer_git.stdout,
    )


# %% the session rules


def test_every_session_loads_the_session_rules(
    session_start_repository: ScratchRepository,
):
    """
    The local instructions carry the plugin's session rules unchanged, so every skill a
    session runs is bound by them.
    """
    result = publish_and_run(session_start_repository)
    assert result.returncode == 0, result.stderr
    claude_local = TextFile(
        path=session_start_repository.project_root
        / PersonalNotesPath.LOCAL_INSTRUCTIONS
    ).read()
    assert (
        ClaudeLocalSection.SESSION_RULES.within(text=claude_local)
        == TextFile(
            path=RepositoryLocation.HOOKS / PluginLocation.SESSION_RULES.name
        ).read()
    )


class RepositoryRuleFile(StrEnum):
    """
    A file a repository states its rules in that no location of basstler's names.
    """

    CONTRIBUTING = "CONTRIBUTING.md"
    """
    How to contribute to the repository.
    """


def test_the_session_rules_say_where_a_repository_states_its_commit_rules():
    """
    Those rules hold against a reminder or hook asking for what they forbid.
    """
    rules = TextFile(
        path=RepositoryLocation.HOOKS / PluginLocation.SESSION_RULES.name
    ).read()

    assert ProjectLocation.AGENTS_INSTRUCTIONS.as_posix() in rules
    assert RepositoryRuleFile.CONTRIBUTING in rules


def test_a_session_with_no_personal_notes_still_loads_the_session_rules(
    session_start_repository: ScratchRepository,
):
    """
    The session rules do not depend on the user having written any notes.
    """
    session_start_repository.publish_notes_branch(
        files={ProjectLocation.GIT_IDENTITY: SCRATCH_IDENTITY.to_git_config_file()}
    )
    result = run_session_start(session_start_repository)
    assert result.returncode == 0, result.stderr
    claude_local = TextFile(
        path=session_start_repository.project_root
        / PersonalNotesPath.LOCAL_INSTRUCTIONS
    ).read()
    assert (
        ClaudeLocalSection.SESSION_RULES.within(text=claude_local)
        == TextFile(
            path=RepositoryLocation.HOOKS / PluginLocation.SESSION_RULES.name
        ).read()
    )


# %% someone who uses neither plans nor personal notes


def test_reports_nothing_when_no_notes_branch_exists(
    session_start_repository: ScratchRepository,
):
    """Reports nothing when no notes branch exists."""
    session_start_repository.run_git(
        GitSubcommand.CHECKOUT,
        GitOption.QUIET,
        GitOption.NEW_BRANCH,
        ScratchBranch.WORK,
    )

    result = run_session_start(session_start_repository)

    assert result.returncode == 0, result.stderr
    assert result.stdout == ""
    assert not (
        session_start_repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
    ).exists()


# %% a notes repository the session cannot reach


@pytest.fixture
def unreachable_notes_repository(
    session_start_repository: ScratchRepository,
) -> ScratchRepository:
    """
    The scratch repository, with the access check reporting its notes repository as one
    this session cannot reach.

    :param session_start_repository: The scratch repository and notes remote.
    :return: The same repository.
    """
    session_start_repository.replace_package_module(
        module=access, stand_in=DatasetLocation.NOTES_ACCESS_STUB
    )
    return session_start_repository


def test_a_notes_repository_it_cannot_reach_is_reported_under_the_notes_line(
    unreachable_notes_repository: ScratchRepository,
):
    """A notes repository it cannot reach is reported under the notes line."""
    result = publish_and_run(unreachable_notes_repository)

    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    notes_line = lines.index(
        next(
            line
            for line in lines
            if line.startswith(f"  {SummaryLine.PERSONAL_NOTES}:")
        )
    )
    assert lines[notes_line + 1] == f"    {access.__name__}"


def test_a_notes_branch_it_cannot_fetch_from_an_unreachable_repository_is_reported(
    unreachable_notes_repository: ScratchRepository,
):
    """
    A notes branch that could not be fetched because its repository is not attached is
    said, instead of the session starting with no word about its notes.
    """
    unreachable_notes_repository.run_git(
        GitSubcommand.CHECKOUT,
        GitOption.QUIET,
        GitOption.NEW_BRANCH,
        ScratchBranch.WORK,
    )

    result = run_session_start(unreachable_notes_repository)

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.PERSONAL_NOTES) == summary_message(
        SummaryMessage.NOTES_NOT_REACHED
    )
    assert f"    {access.__name__}" in result.stdout.splitlines()


# %% a notes repository the pointer on origin's notes branch names

POINTED_NOTES = "the notes the separate repository holds\n"
"""
The personal notes the separate notes repository holds.
"""


@pytest.fixture
def pointing_origin(session_start_repository: ScratchRepository) -> ScratchRepository:
    """
    The scratch repository as a fresh clone of a project whose notes live in a separate
    repository: no setting names the notes remote, and origin's notes branch holds only
    a pointer to the repository holding the notes.

    :param session_start_repository: The scratch repository and notes remote.
    :return: The same repository.
    """
    repository = session_start_repository
    repository.run_git(
        GitSubcommand.CONFIGURATION,
        GitOption.UNSET,
        PersonalNotesSetting.REMOTE.git_config_key,
    )
    repository.publish_notes_branch(
        files={
            ProjectLocation.PERSONAL_NOTES_DOCUMENT: POINTED_NOTES,
            ProjectLocation.GIT_IDENTITY: SCRATCH_IDENTITY.to_git_config_file(),
        }
    )
    repository.serve_url_from_notes_remote(clone_url=RepositoryAddressSample.URL)
    point_origin_at(repository, RepositoryAddressSample.URL)
    return repository


def point_origin_at(repository: ScratchRepository, notes_repository: str) -> None:
    """
    :param repository: The scratch repository.
    :param notes_repository: The repository origin's pointer is to name.
    """
    repository.publish_origin_notes_branch(
        files={
            ProjectLocation.NOTES_REPOSITORY_POINTER: (
                repository.notes_repository_pointer(repository=notes_repository)
            )
        }
    )


def loaded_notes(repository: ScratchRepository) -> str:
    """
    :param repository: The scratch repository session start ran in.
    :return: The personal notes it loaded into the local instructions.
    """
    return ClaudeLocalSection.PERSONAL_NOTES.within(
        text=TextFile(
            path=repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
        ).read()
    )


def test_a_fresh_clone_loads_the_notes_of_the_repository_origin_points_to(
    pointing_origin: ScratchRepository,
):
    """
    A clone no setting points anywhere reads the notes from the repository origin's
    pointer names, and says so.
    """
    result = run_session_start(pointing_origin)

    assert result.returncode == 0, result.stderr
    assert loaded_notes(pointing_origin) == POINTED_NOTES
    assert summary_value(
        result.stdout, SummaryLine.NOTES_REPOSITORY
    ) == summary_message(
        SummaryMessage.NOTES_REPOSITORY_FOLLOWED, RepositoryAddressSample.URL
    )


def test_every_later_notes_read_and_write_goes_to_the_repository_origin_points_to(
    pointing_origin: ScratchRepository,
):
    """
    Every hook sourcing the shell configuration after session start resolves the
    remote session start followed, without reading the pointer again.
    """
    run_session_start(pointing_origin)

    assert (
        pointing_origin.configuration_value(
            variable_name=ConfigurationVariable.NOTES_REMOTE
        )
        == RepositoryAddressSample.URL
    )


def test_the_followed_pointer_is_recorded_where_the_package_reads_it(
    pointing_origin: ScratchRepository,
):
    """
    The shell records the followed pointer in the file the package reads it from.
    """
    common_directory = pointing_origin.run_git(
        GitSubcommand.REVISION_PARSE,
        GitOption.ABSOLUTE_PATHS,
        GitOption.COMMON_GIT_DIRECTORY,
    ).stdout.strip()

    assert (
        Path(
            pointing_origin.configuration_value(
                variable_name=ConfigurationVariable.NOTES_REPOSITORY_RECORD
            )
        )
        == Path(common_directory) / RepositoryStateLocation.NOTES_REPOSITORY_RECORD
    )


def test_a_configured_notes_remote_wins_over_origin_s_pointer(
    pointing_origin: ScratchRepository,
):
    """
    A clone that names its notes remote never reads the pointer, so the pointer naming
    an empty repository changes nothing.
    """
    point_origin_at(
        pointing_origin,
        str(initialize_bare_repository(pointing_origin.project_root.parent / "empty")),
    )
    pointing_origin.resolve_notes_remote_to()

    result = run_session_start(pointing_origin)

    assert result.returncode == 0, result.stderr
    assert loaded_notes(pointing_origin) == POINTED_NOTES
    assert f"  {SummaryLine.NOTES_REPOSITORY}:" not in result.stdout


def test_a_pointer_naming_origin_itself_is_refused(
    pointing_origin: ScratchRepository,
):
    """
    A pointer naming origin itself is a cycle: refused, reported, and the notes stay on
    origin.
    """
    assert pointing_origin.work_remote_path is not None
    point_origin_at(pointing_origin, str(pointing_origin.work_remote_path))

    result = run_session_start(pointing_origin)

    assert result.returncode == 0, result.stderr
    assert summary_value(
        result.stdout, SummaryLine.NOTES_REPOSITORY
    ) == summary_message(
        SummaryMessage.NOTES_REPOSITORY_POINTER_NAMES_ORIGIN,
        str(pointing_origin.work_remote_path),
    )
    assert (
        pointing_origin.configuration_value(
            variable_name=ConfigurationVariable.NOTES_REMOTE
        )
        == PersonalNotesSetting.REMOTE.default
    )


def test_a_pointer_naming_no_repository_is_reported(
    pointing_origin: ScratchRepository,
):
    """
    An empty pointer is refused and reported, and the notes stay on origin.
    """
    pointing_origin.publish_origin_notes_branch(
        files={ProjectLocation.NOTES_REPOSITORY_POINTER: ""}
    )

    result = run_session_start(pointing_origin)

    assert result.returncode == 0, result.stderr
    assert summary_value(
        result.stdout, SummaryLine.NOTES_REPOSITORY
    ) == summary_message(
        SummaryMessage.NOTES_REPOSITORY_POINTER_UNREADABLE,
        ProjectLocation.NOTES_REPOSITORY_POINTER,
    )
    assert (
        pointing_origin.configuration_value(
            variable_name=ConfigurationVariable.NOTES_REMOTE
        )
        == PersonalNotesSetting.REMOTE.default
    )


def test_a_pointer_back_to_origin_from_the_notes_repository_is_never_followed(
    pointing_origin: ScratchRepository,
):
    """
    One hop only: a notes repository whose own notes branch points back to origin is a
    cycle, reported rather than followed.
    """
    assert pointing_origin.work_remote_path is not None
    pointing_origin.update_notes_branch_file(
        relative_path=ProjectLocation.NOTES_REPOSITORY_POINTER,
        content=pointing_origin.notes_repository_pointer(
            repository=str(pointing_origin.work_remote_path)
        ),
    )

    result = run_session_start(pointing_origin)

    assert result.returncode == 0, result.stderr
    assert summary_value(
        result.stdout, SummaryLine.NOTES_REPOSITORY
    ) == summary_message(
        SummaryMessage.NOTES_REPOSITORY_SECOND_POINTER,
        RepositoryAddressSample.URL,
    )
    assert (
        pointing_origin.configuration_value(
            variable_name=ConfigurationVariable.NOTES_REMOTE
        )
        == RepositoryAddressSample.URL
    )


POINTER_TOKEN = "a-token-of-no-known-shape"
"""
A credential only its place in a URL tells apart from other text.
"""


@dataclass(frozen=True, kw_only=True)
class CredentialPointer:
    """
    A pointer whose URL holds a credential, and the row reporting it.
    """

    situation: SummaryMessage
    """
    What the notes repository row says.
    """

    repository_name: str
    """
    The repository the pointer names.
    """

    points_on: bool = False
    """
    Whether the repository it names holds a pointer of its own.
    """


@pytest.mark.parametrize(
    "pointer",
    [
        CredentialPointer(
            situation=SummaryMessage.NOTES_REPOSITORY_FOLLOWED,
            repository_name="owner/notes",
        ),
        CredentialPointer(
            situation=SummaryMessage.NOTES_REPOSITORY_POINTER_NAMES_ORIGIN,
            repository_name="owner/project",
        ),
        CredentialPointer(
            situation=SummaryMessage.NOTES_REPOSITORY_SECOND_POINTER,
            repository_name="owner/notes",
            points_on=True,
        ),
    ],
    ids=lambda pointer: pointer.situation.name,
)
def test_a_pointer_holding_a_credential_is_reported_without_showing_it(
    pointing_origin: ScratchRepository, pointer: CredentialPointer
):
    """
    The row names the repository's address, and below it says to replace the credential.
    """
    address = f"notes.example/{pointer.repository_name}"
    url = f"https://user:{POINTER_TOKEN}@{address}"
    if pointer.points_on:
        pointing_origin.update_notes_branch_file(
            relative_path=ProjectLocation.NOTES_REPOSITORY_POINTER,
            content=pointing_origin.notes_repository_pointer(
                repository="https://notes.example/a/b"
            ),
        )
    point_origin_at(pointing_origin, url)
    pointing_origin.serve_origin_as(clone_url="https://notes.example/owner/project")
    pointing_origin.run_git(
        GitSubcommand.CONFIGURATION,
        pointing_origin.url_rewriting_key(
            replacement=str(pointing_origin.notes_remote_path)
        ),
        url,
    )
    declare_playbook(pointing_origin, PlaybookSnippet.EMPTY)

    result = run_session_start(pointing_origin)

    assert result.returncode == 0, result.stderr
    row = summary_message(pointer.situation, f"https://***@{address}")
    warning = summary_message(
        SummaryMessage.NOTES_REPOSITORY_POINTER_HOLDS_CREDENTIAL,
        ProjectLocation.NOTES_REPOSITORY_POINTER,
    )
    assert f"  {SummaryLine.NOTES_REPOSITORY}: {row}\n    {warning}\n" in result.stdout
    assert POINTER_TOKEN not in result.stdout + result.stderr


def test_a_pointer_removed_from_origin_returns_the_notes_to_origin(
    pointing_origin: ScratchRepository,
):
    """
    Each session start reads the pointer again, so removing it forgets the repository
    it named.
    """
    run_session_start(pointing_origin)
    pointing_origin.publish_origin_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES_DOCUMENT: "origin's own notes\n"}
    )

    result = run_session_start(pointing_origin)

    assert result.returncode == 0, result.stderr
    assert loaded_notes(pointing_origin) == "origin's own notes\n"
    assert (
        pointing_origin.configuration_value(
            variable_name=ConfigurationVariable.NOTES_REMOTE
        )
        == PersonalNotesSetting.REMOTE.default
    )


# %% the notes fetched in the shell, where the package cannot fetch them


def follow_the_pointer(repository: ScratchRepository) -> None:
    """
    Leave origin's pointer as it is: naming the repository that holds the notes.

    :param repository: The scratch repository.
    """


def point_origin_at_itself(repository: ScratchRepository) -> None:
    """
    :param repository: The scratch repository.
    """
    point_origin_at(repository, str(repository.work_remote_path))


def point_origin_nowhere(repository: ScratchRepository) -> None:
    """
    :param repository: The scratch repository.
    """
    repository.publish_origin_notes_branch(
        files={ProjectLocation.NOTES_REPOSITORY_POINTER: ""}
    )


def point_back_to_origin(repository: ScratchRepository) -> None:
    """
    :param repository: The scratch repository.
    """
    repository.update_notes_branch_file(
        relative_path=ProjectLocation.NOTES_REPOSITORY_POINTER,
        content=repository.notes_repository_pointer(
            repository=str(repository.work_remote_path)
        ),
    )


def put_a_credential_in_the_pointer(repository: ScratchRepository) -> None:
    """
    :param repository: The scratch repository.
    """
    url = f"https://user:{POINTER_TOKEN}@notes.example/owner/notes"
    point_origin_at(repository, url)
    repository.run_git(
        GitSubcommand.CONFIGURATION,
        repository.url_rewriting_key(replacement=str(repository.notes_remote_path)),
        url,
    )


def put_a_space_before_the_address(repository: ScratchRepository) -> None:
    """
    :param repository: The scratch repository.
    """
    point_origin_at(repository, AddressOfNoRepository.SPACE_BEFORE_AN_ADDRESS)


def put_a_space_after_the_address(repository: ScratchRepository) -> None:
    """
    Name the notes repository by a URL that git takes with the space.

    :param repository: The scratch repository.
    """
    url = f"{RepositoryAddressSample.URL} "
    point_origin_at(repository, url)
    repository.run_git(
        GitSubcommand.CONFIGURATION,
        repository.url_rewriting_key(replacement=str(repository.notes_remote_path)),
        url,
    )


def configure_the_remote_of_the_notes(repository: ScratchRepository) -> None:
    """
    Name the notes remote, while origin's pointer names an empty repository.

    :param repository: The scratch repository.
    """
    empty = initialize_bare_repository(repository.project_root.parent / "empty")
    point_origin_at(repository, str(empty))
    repository.resolve_notes_remote_to()


def replace_the_pointer_by_notes(repository: ScratchRepository) -> None:
    """
    Follow the pointer in one session start, and keep the notes on origin from then on.

    :param repository: The scratch repository.
    """
    run_session_start(repository)
    repository.publish_origin_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES_DOCUMENT: "origin's own notes\n"}
    )


@dataclass(frozen=True, kw_only=True)
class NotesOfASessionStart:
    """
    What a session start did with the notes it fetched.
    """

    rows: str
    """
    The summary's rows on the notes and on their repository.
    """

    local_instructions: str
    """
    What it wrote into the project's local instructions.
    """

    remote: str
    """
    The remote every later read and write of the notes uses.
    """

    @classmethod
    def from_run_in(cls, *, repository: ScratchRepository) -> NotesOfASessionStart:
        """
        :param repository: The scratch repository to run a session start in.
        :return: What it did there.
        """
        result = run_session_start(repository)
        assert result.returncode == 0, result.stderr
        return cls(
            rows=result.stdout.partition(f"  {SummaryLine.CITED_NAMES}:")[0],
            local_instructions=TextFile(
                path=repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
            ).read(),
            remote=repository.configuration_value(
                variable_name=ConfigurationVariable.NOTES_REMOTE
            ),
        )


@pytest.mark.parametrize(
    "arrange",
    [
        follow_the_pointer,
        point_origin_at_itself,
        point_origin_nowhere,
        point_back_to_origin,
        put_a_credential_in_the_pointer,
        put_a_space_before_the_address,
        put_a_space_after_the_address,
        configure_the_remote_of_the_notes,
        replace_the_pointer_by_notes,
    ],
    ids=lambda arrange: arrange.__name__,
)
def test_the_shell_does_with_a_pointer_what_the_package_does(
    pointing_origin: ScratchRepository, arrange: Callable[[ScratchRepository], None]
):
    """
    A session start before the package's first install follows, refuses and reports a
    pointer the same way. The shell runs first, so nothing the package left helps it.
    """
    declare_playbook(pointing_origin, PlaybookSnippet.EMPTY)
    arrange(pointing_origin)
    pointing_origin.replace_package_module(
        module=session_notes, stand_in=DatasetLocation.MODULE_FAILING_TO_IMPORT_STUB
    )
    in_the_shell = NotesOfASessionStart.from_run_in(repository=pointing_origin)
    pointing_origin.replace_package_module(
        module=session_notes, stand_in=Path(session_notes.__file__)
    )

    assert in_the_shell == NotesOfASessionStart.from_run_in(repository=pointing_origin)


def test_the_shell_fetches_the_notes_where_the_package_fails_midway(
    session_start_repository: ScratchRepository,
):
    """
    The rows a failing command printed are not all it had to say.
    """
    session_start_repository.publish_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES_DOCUMENT: "- a rule\n"}
    )
    session_start_repository.resolve_notes_remote_to()
    session_start_repository.replace_package_module(
        module=session_notes,
        stand_in=DatasetLocation.MODULE_FAILING_AFTER_ITS_FIRST_ROW_STUB,
    )

    result = run_session_start(session_start_repository)

    assert result.returncode == 0, result.stderr
    assert loaded_notes(session_start_repository) == "- a rule\n"


# %% the plan line


def test_reports_no_plans_when_none_are_tracked(
    session_start_repository: ScratchRepository,
):
    """Reports no plans when none are tracked."""
    result = publish_and_run(session_start_repository)

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.PLAN) == summary_message(
        SummaryMessage.NO_PLANS_TRACKED, ScratchBranch.PERSONAL_NOTES
    )


def test_names_the_missing_item_when_other_plans_are_tracked(
    session_start_repository: ScratchRepository,
):
    """Names the missing item when other plans are tracked."""
    result = publish_and_run(
        session_start_repository,
        {
            PersonalNotesPath.BRANCH_INDEX: branch_index(
                {
                    "some-other-branch": PLAN_IDENTIFIER,
                    "a-third-branch": "another-plan",
                }
            ),
            MANIFEST_PATH: PLAN_MANIFEST,
        },
    )

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.PLAN) == summary_message(
        SummaryMessage.NO_PLAN_ITEM_TRACKS_BRANCH, ScratchBranch.WORK, "2"
    )


@pytest.mark.parametrize(
    ("tracked_branch", "untracked_branch"),
    [("7.3", "7.30"), ("012", "12"), ("1e3", "1000")],
)
def test_a_branch_equal_only_as_a_number_is_not_the_tracked_one(
    session_start_repository: ScratchRepository,
    tracked_branch: str,
    untracked_branch: str,
):
    """
    A plan is found for the branch the index names, not for another whose name is the
    same number.
    """
    publish_notes(
        session_start_repository,
        {
            PersonalNotesPath.BRANCH_INDEX: branch_index(
                {tracked_branch: PLAN_IDENTIFIER}
            )
        },
    )

    found = session_start_repository.configuration_output(
        command=f"{ShellConfigurationFunction.FETCH_PERSONAL_NOTES_BRANCH}"
        f" && {ShellConfigurationFunction.PLAN_ID_FOR_BRANCH} {untracked_branch}"
        " && echo separator"
        f" && {ShellConfigurationFunction.PLAN_ID_FOR_BRANCH} {tracked_branch}"
    )

    assert found.splitlines() == ["separator", PLAN_IDENTIFIER]


def test_a_session_does_not_load_the_plan_of_a_branch_equal_only_as_a_number(
    session_start_repository: ScratchRepository,
):
    """
    A session on ``7.30`` does not take the plan that tracks ``7.3``.
    """
    publish_notes(
        session_start_repository,
        {
            PersonalNotesPath.BRANCH_INDEX: branch_index({"7.3": PLAN_IDENTIFIER}),
            MANIFEST_PATH: PLAN_MANIFEST,
        },
    )
    session_start_repository.run_git(
        GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.NEW_BRANCH, "7.30"
    )

    result = run_session_start(session_start_repository)

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.PLAN) == summary_message(
        SummaryMessage.NO_PLAN_ITEM_TRACKS_BRANCH, "7.30", "1"
    )


def test_reports_the_plan_that_tracks_this_branch(
    session_start_repository: ScratchRepository,
):
    """Reports the plan that tracks this branch."""
    result = publish_and_run(
        session_start_repository,
        {
            PersonalNotesPath.BRANCH_INDEX: branch_index(
                {ScratchBranch.WORK: PLAN_IDENTIFIER}
            ),
            MANIFEST_PATH: PLAN_MANIFEST_WITH_TRACKING_ISSUE,
        },
    )

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.PLAN) == summary_message(
        SummaryMessage.BRANCH_TRACKED_IN_PLAN, PLAN_IDENTIFIER, TRACKING_ISSUE
    )


def test_reports_a_tracked_plan_that_has_no_tracking_issue(
    session_start_repository: ScratchRepository,
):
    """Reports a tracked plan that has no tracking issue."""
    result = publish_and_run(
        session_start_repository,
        {
            PersonalNotesPath.BRANCH_INDEX: branch_index(
                {ScratchBranch.WORK: PLAN_IDENTIFIER}
            ),
            MANIFEST_PATH: PLAN_MANIFEST,
        },
    )

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.PLAN) == summary_message(
        SummaryMessage.BRANCH_TRACKED_IN_PLAN, PLAN_IDENTIFIER, "none"
    )


def test_reports_a_tracked_branch_whose_manifest_is_missing(
    session_start_repository: ScratchRepository,
):
    """Reports a tracked branch whose manifest is missing."""
    result = publish_and_run(
        session_start_repository,
        {
            PersonalNotesPath.BRANCH_INDEX: branch_index(
                {ScratchBranch.WORK: PLAN_IDENTIFIER}
            )
        },
    )

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.PLAN) == summary_message(
        SummaryMessage.PLAN_MANIFEST_MISSING,
        PLAN_IDENTIFIER,
        MANIFEST_PATH.as_posix(),
        ScratchBranch.PERSONAL_NOTES,
    )


# %% the recommended models line


def test_reports_recommended_models_as_not_applicable_when_no_plan_tracks_the_branch(
    session_start_repository: ScratchRepository,
):
    """Reports recommended models as not applicable when no plan tracks the branch."""
    result = publish_and_run(session_start_repository)

    assert result.returncode == 0, result.stderr
    assert summary_value(
        result.stdout, SummaryLine.RECOMMENDED_MODELS
    ) == summary_message(SummaryMessage.RECOMMENDED_MODELS_NOT_APPLICABLE)


def without_difficulty(manifest: PlanManifest, item_identifier: str) -> PlanManifest:
    """
    :return: *manifest* with the named item's ``difficulty`` removed.
    """
    items = [
        (
            {
                key: value
                for key, value in item.content.items()
                if key != ManifestKey.DIFFICULTY.key
            }
            if item.identifier == item_identifier
            else item.content
        )
        for item in manifest.items
    ]
    return PlanManifest(content={**manifest.content, ManifestKey.ITEMS.key: items})


def test_reports_every_item_of_the_tracked_plan_as_having_a_recommended_model(
    session_start_repository: ScratchRepository,
    tracked_plan: LandedItemsPlan,
    tmp_path: Path,
):
    """Reports every item of the tracked plan as having a recommended model."""
    result = publish_tracked_plan_and_run(
        session_start_repository, tracked_plan.manifest, tmp_path
    )

    assert result.returncode == 0, result.stderr
    assert summary_value(
        result.stdout, SummaryLine.RECOMMENDED_MODELS
    ) == summary_message(
        SummaryMessage.RECOMMENDED_MODELS_ALL_SET, tracked_plan.manifest.identifier
    )


def test_names_the_items_of_the_tracked_plan_without_a_recommended_model(
    session_start_repository: ScratchRepository,
    tracked_plan: LandedItemsPlan,
    tmp_path: Path,
):
    """
    An item whose difficulty was never judged has no recommended model to show.
    """
    queued_item = tracked_plan.item_with_status(status=ItemStatus.NOT_STARTED)
    manifest = without_difficulty(tracked_plan.manifest, queued_item.identifier)

    result = publish_tracked_plan_and_run(session_start_repository, manifest, tmp_path)

    assert result.returncode == 0, result.stderr
    assert summary_value(
        result.stdout, SummaryLine.RECOMMENDED_MODELS
    ) == summary_message(
        SummaryMessage.RECOMMENDED_MODELS_UNSET,
        manifest.identifier,
        queued_item.identifier,
    )


# %% the item a tracked branch loads


@pytest.fixture
def tracked_plan() -> LandedItemsPlan:
    """
    The three-item plan, with its open item moved onto the work branch.
    """
    plan = LandedItemsPlan.read()
    open_item = plan.item_with_status(status=ItemStatus.IN_PROGRESS)
    items = [
        (
            {**item.content, ManifestKey.BRANCH.key: str(ScratchBranch.WORK)}
            if item == open_item
            else item.content
        )
        for item in plan.manifest.items
    ]
    return LandedItemsPlan(
        manifest=PlanManifest(
            content={**plan.manifest.content, ManifestKey.ITEMS.key: items}
        )
    )


def publish_tracked_plan_and_run(
    repository: ScratchRepository,
    manifest: PlanManifest,
    scratch_directory: Path,
    environment: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """
    Publish *manifest* as the plan tracking the work branch and run session-start.sh.

    :param scratch_directory: Where the manifest is written before it is published.
    :param environment: Variables to set for the hook's run.
    :return: The finished session-start.sh process.
    """
    manifest_path = scratch_directory / PlanDocument.MANIFEST
    manifest.write(path=manifest_path)
    plan_directory = ProjectLocation.PLANS / manifest.identifier
    return publish_and_run(
        repository,
        {
            PersonalNotesPath.BRANCH_INDEX: branch_index(
                {ScratchBranch.WORK: manifest.identifier}
            ),
            plan_directory / PlanDocument.MANIFEST: TextFile(path=manifest_path).read(),
            plan_directory / PlanDocument.ROADMAP: TextFile(
                path=DatasetLocation.ROADMAP_OF_STANDING_RULES
            ).read(),
        },
        environment,
    )


def run_on_tracked_branch(
    repository: ScratchRepository, manifest: PlanManifest, scratch_directory: Path
) -> str:
    """
    Publish *manifest* as the plan tracking the work branch, run session-start.sh, and
    return the CLAUDE.local.md it wrote.

    :param scratch_directory: Where the manifest is written before it is published.
    """
    result = publish_tracked_plan_and_run(repository, manifest, scratch_directory)
    assert result.returncode == 0, result.stderr
    return TextFile(
        path=repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
    ).read()


def published_manifest(repository: ScratchRepository, plan_identifier: str) -> Path:
    """
    :return: The plan's manifest in a fresh clone of the notes branch.
    """
    checkout = repository.clone_notes_branch(
        destination=repository.project_root.parent / "verify"
    )
    return checkout / ProjectLocation.PLANS / plan_identifier / PlanDocument.MANIFEST


def test_a_tracked_branch_loads_only_its_own_item(
    session_start_repository: ScratchRepository,
    tracked_plan: LandedItemsPlan,
    tmp_path: Path,
):
    """A tracked branch loads only its own item."""
    claude_local = run_on_tracked_branch(
        session_start_repository, tracked_plan.manifest, tmp_path
    )
    manifest = tracked_plan.manifest
    assert ClaudeLocalSection.PLAN_ITEM.within(
        text=claude_local
    ) == manifest.item_summary(item=manifest.item_on_branch(branch=ScratchBranch.WORK))
    queued_item = tracked_plan.item_with_status(status=ItemStatus.NOT_STARTED)
    assert queued_item.identifier not in claude_local


def test_a_tracked_branch_loads_the_plan_s_standing_rules(
    session_start_repository: ScratchRepository,
    tracked_plan: LandedItemsPlan,
    tmp_path: Path,
):
    """A tracked branch loads the plan s standing rules."""
    claude_local = run_on_tracked_branch(
        session_start_repository, tracked_plan.manifest, tmp_path
    )
    assert (
        TextFile(path=DatasetLocation.ROADMAP_OF_STANDING_RULES).read() in claude_local
    )


# %% branches no plan item can ever track


# %% every plan's merged items


def dropped_items_of(manifest: PlanManifest, *statuses: ItemStatus) -> list[str]:
    """
    :param manifest: A plan.
    :param statuses: The statuses of the items dropped from it.
    :return: Those items as the merged items line names them.
    """
    return sorted(
        f"{manifest.identifier}/{item.identifier}"
        for item in manifest.items
        if item.status in statuses
    )


def test_a_merged_item_of_the_loaded_plan_is_recorded_done_and_dropped(
    session_start_repository: ScratchRepository,
    tracked_plan: LandedItemsPlan,
    tmp_path: Path,
):
    """
    The plan tracking the branch is saved without the item whose pull request merged.
    """
    in_progress = tracked_plan.item_with_status(status=ItemStatus.IN_PROGRESS)

    result = publish_tracked_plan_and_run(
        session_start_repository,
        tracked_plan.manifest,
        tmp_path,
        {
            PullRequestStubVariable.RECORDING: DatasetLocation.IN_PROGRESS_ITEM_MERGED.as_posix()
        },
    )

    assert result.returncode == 0, result.stderr
    assert (
        summary_value(result.stdout, SummaryLine.MERGED_ITEMS)
        == MergedItemsSummary(
            dropped_items=dropped_items_of(
                tracked_plan.manifest, ItemStatus.DONE, ItemStatus.IN_PROGRESS
            )
        ).line
    )
    saved = PlanManifest.from_file(
        path=published_manifest(
            session_start_repository, tracked_plan.manifest.identifier
        )
    )
    assert (
        saved
        == tracked_plan.manifest.mark_items_done(
            identifiers={in_progress.identifier}
        ).without_landed_items()
    )


def test_merged_items_are_recorded_as_the_recorded_identity_from_a_fresh_clone(
    session_start_repository: ScratchRepository,
    tracked_plan: LandedItemsPlan,
    tmp_path: Path,
):
    """
    The commit is made before the clone is given the identity the notes record.
    """
    publish_tracked_plan_and_run(
        session_start_repository, tracked_plan.manifest, tmp_path
    )
    session_start_repository.record_git_identity(identity=IdentitySample.OWNER.value)
    container = session_start_repository.leave_identity_to_the_computer()
    assert SCRATCH_IDENTITY in session_start_repository.latest_notes_commit()

    result = run_session_start(
        session_start_repository,
        {
            **container,
            PullRequestStubVariable.RECORDING: DatasetLocation.IN_PROGRESS_ITEM_MERGED.as_posix(),
        },
    )

    assert result.returncode == 0, result.stderr
    saved = PlanManifest.from_file(
        path=published_manifest(
            session_start_repository, tracked_plan.manifest.identifier
        )
    )
    assert saved != tracked_plan.manifest
    assert (
        session_start_repository.latest_notes_commit()
        == (IdentitySample.OWNER.value,) * 2
    )


def test_a_merged_item_of_a_plan_no_branch_here_tracks_is_recorded_done_and_dropped(
    session_start_repository: ScratchRepository,
    tracked_plan: LandedItemsPlan,
    tmp_path: Path,
):
    """
    Every plan on the notes branch is recorded, not only the one tracking this branch.
    """
    in_progress = tracked_plan.item_with_status(status=ItemStatus.IN_PROGRESS)
    manifest_path = tmp_path / PlanDocument.MANIFEST
    tracked_plan.manifest.write(path=manifest_path)
    plan_directory = ProjectLocation.PLANS / tracked_plan.manifest.identifier

    result = publish_and_run(
        session_start_repository,
        {
            plan_directory / PlanDocument.MANIFEST: TextFile(path=manifest_path).read(),
            plan_directory / PlanDocument.ROADMAP: TextFile(
                path=DatasetLocation.ROADMAP_OF_STANDING_RULES
            ).read(),
        },
        {
            PullRequestStubVariable.RECORDING: DatasetLocation.IN_PROGRESS_ITEM_MERGED.as_posix()
        },
    )

    assert result.returncode == 0, result.stderr
    saved = PlanManifest.from_file(
        path=published_manifest(
            session_start_repository, tracked_plan.manifest.identifier
        )
    )
    assert (
        saved
        == tracked_plan.manifest.mark_items_done(
            identifiers={in_progress.identifier}
        ).without_landed_items()
    )


def test_plans_with_nothing_landed_are_left_as_they_were(
    session_start_repository: ScratchRepository,
    tracked_plan: LandedItemsPlan,
    tmp_path: Path,
):
    """Plans with nothing landed are left as they were."""
    unlanded = PlanManifest(
        content={
            **tracked_plan.manifest.content,
            ManifestKey.ITEMS.key: [
                item.content
                for item in tracked_plan.manifest.items
                if item.status is not ItemStatus.DONE
            ],
        }
    )

    result = publish_tracked_plan_and_run(session_start_repository, unlanded, tmp_path)

    assert result.returncode == 0, result.stderr
    assert (
        summary_value(result.stdout, SummaryLine.MERGED_ITEMS)
        == MergedItemsSummary().line
    )
    saved = PlanManifest.from_file(
        path=published_manifest(session_start_repository, unlanded.identifier)
    )
    assert saved == unlanded


def test_recording_merged_items_fetches_the_notes_no_second_time(
    session_start_repository: ScratchRepository,
    tracked_plan: LandedItemsPlan,
    tmp_path: Path,
):
    """
    They start from the notes the session start has just fetched.
    """
    trace = tmp_path / "git-programs"

    result = publish_tracked_plan_and_run(
        session_start_repository,
        tracked_plan.manifest,
        tmp_path,
        {
            PullRequestStubVariable.RECORDING: (
                DatasetLocation.IN_PROGRESS_ITEM_MERGED.as_posix()
            ),
            GitVariable.TRACE_PROGRAMS: trace.as_posix(),
        },
    )

    assert result.returncode == 0, result.stderr
    fetches_of_notes = [
        line
        for line in TextFile(path=trace).read().splitlines()
        if " start " in line
        and f" {RemoteSubcommand.FETCH} " in line
        and f"{ReferenceNamespace.BRANCHES}/{ScratchBranch.PERSONAL_NOTES}" in line
    ]
    assert len(fetches_of_notes) == 1


def test_unread_pull_requests_are_reported_and_leave_the_plan_as_it_was(
    session_start_repository: ScratchRepository,
    tracked_plan: LandedItemsPlan,
    tmp_path: Path,
):
    """
    Pull requests that cannot be read are reported as not checked.
    """
    result = publish_tracked_plan_and_run(
        session_start_repository,
        tracked_plan.manifest,
        tmp_path,
        {PullRequestStubVariable.RECORDING: str(tmp_path / "no-recording.json")},
    )

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.MERGED_ITEMS) == summary_message(
        SummaryMessage.MERGED_ITEMS_NOT_CHECKED
    )
    saved = PlanManifest.from_file(
        path=published_manifest(
            session_start_repository, tracked_plan.manifest.identifier
        )
    )
    assert saved == tracked_plan.manifest


def test_the_every_plan_subcommand_matches_the_shell_configuration(
    session_start_repository: ScratchRepository,
):
    """The every plan subcommand matches the shell configuration."""
    assert session_start_repository.configuration_value(
        variable_name="PLAN_MERGED_ITEMS_EVERY_PLAN_COMMAND"
    ) == str(MergedItemsCommand.EVERY_PLAN)


def test_reports_merged_items_as_not_applicable_when_the_notes_hold_no_plans(
    session_start_repository: ScratchRepository,
):
    """Reports merged items as not applicable when the notes hold no plans."""
    result = publish_and_run(session_start_repository)

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.MERGED_ITEMS) == summary_message(
        SummaryMessage.MERGED_ITEMS_NO_PLANS
    )


def test_reports_plan_as_not_applicable_on_the_default_branch(
    session_start_repository: ScratchRepository,
):
    """Reports plan as not applicable on the default branch."""
    session_start_repository.publish_notes_branch(
        files={
            ProjectLocation.PERSONAL_NOTES_DOCUMENT: "personal notes\n",
            PersonalNotesPath.BRANCH_INDEX: branch_index(
                {ScratchBranch.WORK: PLAN_IDENTIFIER}
            ),
            MANIFEST_PATH: PLAN_MANIFEST,
        }
    )
    session_start_repository.run_git(
        GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.NEW_BRANCH, "main"
    )

    result = run_session_start(session_start_repository)

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.PLAN) == summary_message(
        SummaryMessage.PLAN_NOT_APPLICABLE
    )


def test_reports_plan_as_not_applicable_on_the_notes_branch(
    session_start_repository: ScratchRepository,
):
    """Reports plan as not applicable on the notes branch."""
    session_start_repository.publish_notes_branch(
        files={
            ProjectLocation.PERSONAL_NOTES_DOCUMENT: "personal notes\n",
            PersonalNotesPath.BRANCH_INDEX: branch_index(
                {ScratchBranch.WORK: PLAN_IDENTIFIER}
            ),
            MANIFEST_PATH: PLAN_MANIFEST,
        }
    )
    session_start_repository.run_git(
        GitSubcommand.CHECKOUT, GitOption.QUIET, ScratchBranch.PERSONAL_NOTES
    )

    result = run_session_start(session_start_repository)

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.PLAN) == summary_message(
        SummaryMessage.PLAN_NOT_APPLICABLE
    )


# %% the setup line

ONE_CHECK_NEEDS_SETUP = (
    "1 check(s) need setup or could not be verified - run /setup-personal-notes:"
)
"""
The setup verdict where one check is listed below it.
"""


def test_reports_setup_as_ok_when_every_check_passes(
    session_start_repository: ScratchRepository,
):
    """Reports setup as ok when every check passes."""
    result = run_with_playbook(session_start_repository, PlaybookSnippet.SETUP_VERDICT)

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.SETUP) == "ok"


def unregister_the_session_start_hook(repository: ScratchRepository) -> None:
    """
    Take the plugin's hook registration away, so exactly one setup check fails.

    :param repository: The fixture-built scratch repository.
    """
    (repository.plugin_root / PluginLocation.HOOKS.value.name / "hooks.json").unlink()


def test_names_every_check_that_needs_setup(
    session_start_repository: ScratchRepository,
):
    """Names every check that needs setup."""
    unregister_the_session_start_hook(session_start_repository)

    result = run_with_playbook(session_start_repository, PlaybookSnippet.SETUP_VERDICT)

    failing_check = "session_start_hook"
    detail = next(
        row.split("\t")[2]
        for row in session_start_repository.run_hook_script(
            script_name=SetupPluginLocation.SETUP_CHECK_SCRIPT.name
        ).stdout.splitlines()
        if row.split("\t")[0] == failing_check
    )
    assert summary_value(result.stdout, SummaryLine.SETUP) == ONE_CHECK_NEEDS_SETUP
    assert f"    {failing_check}: {detail}" in result.stdout


def test_names_every_check_that_could_not_be_verified(
    session_start_repository: ScratchRepository,
):
    """Names every check that could not be verified."""
    result = run_with_playbook(
        session_start_repository,
        PlaybookSnippet.SETUP_VERDICT,
        notes_branch_files={
            SiteWorkflowLocation.PLAN_SITE_DISPATCH: "name: Plan site dispatch\n"
        },
    )

    unverified_check, detail = next(
        (check, detail)
        for check, status, detail in (
            row.split("\t")
            for row in session_start_repository.run_hook_script(
                script_name=SetupPluginLocation.SETUP_CHECK_SCRIPT.name
            ).stdout.splitlines()
        )
        if status == CheckStatus.UNVERIFIED
    )
    assert unverified_check == SetupCheckName.PLAN_SITE
    assert summary_value(result.stdout, SummaryLine.SETUP) == ONE_CHECK_NEEDS_SETUP
    assert (
        f"    {unverified_check} ({CheckStatus.UNVERIFIED}): {detail}" in result.stdout
    )


def test_a_failing_setup_check_does_not_fail_the_hook(
    session_start_repository: ScratchRepository,
):
    """A failing setup check does not fail the hook."""
    unregister_the_session_start_hook(session_start_repository)

    result = run_with_playbook(session_start_repository, PlaybookSnippet.SETUP_VERDICT)

    assert result.returncode == 0, result.stderr
    assert (
        session_start_repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
    ).exists()


# %% the dependencies line


def declaration_file(repository: ScratchRepository) -> Path:
    """
    :param repository: The fixture-built scratch repository.
    :return: Where its scratch checkout declares the package's requirements.
    """
    return repository.package_declaration


def environment_directory(repository: ScratchRepository) -> str:
    """
    :param repository: The fixture-built scratch repository.
    :return: The package's own environment, as the summary line names it.
    """
    return repository.configuration_value(
        variable_name=BasstlerVariable.ENVIRONMENT_DIRECTORY
    )


def package_source(repository: ScratchRepository) -> str:
    """
    :param repository: The fixture-built scratch repository.
    :return: What the installer is handed: the scratch checkout the plugin sits in.
    """
    return repository.configuration_output(
        command=ShellConfigurationFunction.BASSTLER_PACKAGE_SOURCE
    ).strip()


SUPPORTED_PYTHON = ProjectDeclaration.from_this_package().requires_python
"""
The interpreters the package supports, as its metadata states them and so as the
environment has to be asked for.
"""

UNINSTALLABLE_REQUIREMENT = "basstler-no-such-distribution>=1"
"""
A distribution no machine has installed, with a version bound, so the run has something
to install and the summary names its specifier.
"""


def require_the_uninstallable(repository: ScratchRepository) -> None:
    """
    Leave the scratch clone declaring a dependency that is certainly not installed,
    beside the package's own name, which is.

    :param repository: The fixture-built scratch repository.
    """
    TextFile(path=declaration_file(repository)).write(
        text=ProjectDeclaration(
            name=ProjectDeclaration.from_this_package().name,
            dependencies=(UNINSTALLABLE_REQUIREMENT,),
        ).to_toml()
    )


def environment_interpreter(repository: ScratchRepository) -> str:
    """
    :param repository: The fixture-built scratch repository.
    :return: Where the package environment keeps its interpreter, as the shell names it.
    """
    return repository.configuration_value(
        variable_name=ConfigurationVariable.ENVIRONMENT_INTERPRETER
    )


def log_interpreter_runs(
    repository: ScratchRepository, run_log: Path
) -> dict[str, str]:
    """
    Make the package environment's interpreter log each of its runs.

    :param repository: The fixture-built scratch repository.
    :param run_log: The file each run's arguments are appended to, one line a run.
    :return: The variables the hook's run needs for it.
    """
    interpreter = Path(environment_interpreter(repository))
    shutil.copy(DatasetLocation.INTERPRETER_LOGGING_ITS_RUNS_STUB, interpreter)
    interpreter.chmod(FileMode.EXECUTABLE)
    return {
        InterpreterStubVariable.RUN_LOG: str(run_log),
        InterpreterStubVariable.INTERPRETER: sys.executable,
    }


def uv_installer_call(repository: ScratchRepository, **overrides: str) -> str:
    """
    :param repository: The fixture-built scratch repository.
    :param overrides: Variables the run sets.
    :return: The arguments ``uv`` is expected to install the package with: the shell's
        install command after the environment it names and the ``uv`` it runs.
    """
    return repository.configuration_output(
        command=f"{ShellConfigurationFunction.BASSTLER_INSTALL_COMMAND}; "
        f'printf "%s" "${{{ConfigurationVariable.INSTALL_COMMAND}[*]:3}}"',
        **overrides,
    )


def environment_call(repository: ScratchRepository) -> str:
    """
    :param repository: The fixture-built scratch repository.
    :return: The invocation ``uv`` is expected to create the environment with.
    """
    return (
        f"venv --no-project --python {SUPPORTED_PYTHON} "
        f"{environment_directory(repository)}"
    )


def test_installs_nothing_when_every_requirement_is_already_installed(
    session_start_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    The common case, and the one that decides whether installing on every start is
    affordable: nothing is missing, so no installer runs at all.
    """
    stub_bin.install(executable_name=PackageManager.PIP)
    call_log = tmp_path / "pip-calls"

    result = publish_and_run(
        session_start_repository,
        environment={
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of(
                search_path=path_hiding_executables(tmp_path, PackageManager.UV)
            ),
            StubVariable.PIP_CALL_LOG: str(call_log),
        },
    )

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.DEPENDENCIES) == summary_message(
        SummaryMessage.DEPENDENCIES_ALREADY_INSTALLED,
        environment_directory(session_start_repository),
    )
    assert not call_log.exists()


def test_the_step_words_a_complete_environment_as_the_hook_does(
    session_start_repository: ScratchRepository,
):
    """
    Where the record says nothing is missing, the row comes from the step alone.
    """
    result = run_with_playbook(session_start_repository, PlaybookSnippet.PACKAGE_STEPS)

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.DEPENDENCIES) == summary_message(
        SummaryMessage.DEPENDENCIES_ALREADY_INSTALLED,
        environment_directory(session_start_repository),
    )


def test_installs_what_is_missing_though_the_record_says_nothing_is(
    session_start_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    A distribution removed from the environment changes no file the hook compares, so the
    step finds it missing, and the same session start installs it.
    """
    require_the_uninstallable(session_start_repository)
    session_start_repository.record_complete_package()
    stub_bin.install(executable_name=PackageManager.UV)
    call_log = tmp_path / "uv-calls"
    search_path = {
        SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path()
    }

    result = run_with_playbook(
        session_start_repository,
        PlaybookSnippet.PACKAGE_STEPS,
        environment={**search_path, StubVariable.UV_CALL_LOG: str(call_log)},
    )

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.DEPENDENCIES) == summary_message(
        SummaryMessage.DEPENDENCIES_INSTALLED,
        UNINSTALLABLE_REQUIREMENT,
        environment_directory(session_start_repository),
    )
    assert TextFile(path=call_log).read().splitlines() == [
        uv_installer_call(session_start_repository, **search_path)
    ]


def test_an_install_between_two_runs_of_the_steps_loses_no_change_and_no_answer(
    session_start_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    The environment the first run removed is named though the second finds none, and the
    check answers for what the install left.
    """
    project = other_project(session_start_repository)
    abandoned = environment_of(session_start_repository, project)
    DirectoryTree(root=project).remove()
    require_the_uninstallable(session_start_repository)
    session_start_repository.record_complete_package()
    stub_bin.install(executable_name=PackageManager.UV)
    call_log = tmp_path / "uv-calls"

    result = run_with_playbook(
        session_start_repository,
        PlaybookSnippet.PACKAGE_INSTALL_SEEN,
        environment={
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path(),
            StubVariable.UV_CALL_LOG: str(call_log),
            SessionStartStepVariable.CHECKED_FILE: str(call_log),
        },
    )

    assert result.returncode == 0, result.stderr
    assert not abandoned.exists()
    (check,) = (
        PlaybookFile(project_root=session_start_repository.project_root)
        .read()
        .components_of(kind=FileCheck)
    )
    assert (
        summary_value(result.stdout, SummaryLine.ENVIRONMENTS)
        == AbandonedEnvironmentRemoval.row_of(removed=(abandoned,)).line
    )
    assert (
        SummaryRow(summary_label=check.summary_label, line=check.line).rendered
        in result.stdout.splitlines()
    )


def test_a_change_is_reported_though_the_run_after_an_install_fails(
    session_start_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
):
    """
    The install writes its call into the playbook, which can no longer be read.
    """
    project = other_project(session_start_repository)
    abandoned = environment_of(session_start_repository, project)
    DirectoryTree(root=project).remove()
    require_the_uninstallable(session_start_repository)
    session_start_repository.record_complete_package()
    stub_bin.install(executable_name=PackageManager.UV)
    playbook = session_start_repository.project_root / ProjectLocation.PLAYBOOK

    result = run_with_playbook(
        session_start_repository,
        PlaybookSnippet.PACKAGE_INSTALL_SEEN,
        environment={
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path(),
            StubVariable.UV_CALL_LOG: str(playbook),
            SessionStartStepVariable.CHECKED_FILE: str(playbook),
        },
    )

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.SESSION_START_STEPS) == (
        summary_message(
            SummaryMessage.SESSION_START_STEPS_NOT_RUN,
            f"{SyntaxError.__name__}: invalid syntax",
            f'"${{BASSTLER_PYTHON}}" -m {basstler.playbook.session_start.__name__}',
        )
    )
    assert (
        summary_value(result.stdout, SummaryLine.ENVIRONMENTS)
        == AbandonedEnvironmentRemoval.row_of(removed=(abandoned,)).line
    )


def test_the_steps_run_again_once_another_session_completed_the_package(
    session_start_repository: ScratchRepository, tmp_path: Path
):
    """
    This session then finds nothing to install, though its first run of the steps failed
    for what was missing.
    """
    result = run_with_playbook(
        session_start_repository,
        PlaybookSnippet.PACKAGE_COMPLETED_MEANWHILE,
        environment={SessionStartStepVariable.CHECKED_FILE: str(tmp_path / "module")},
    )

    assert result.returncode == 0, result.stderr
    assert f"  {SummaryLine.SESSION_START_STEPS}:" not in result.stdout
    assert (
        summary_value(result.stdout, SummaryLine.ENVIRONMENTS)
        == AbandonedEnvironmentRemoval.row_of(removed=()).line
    )
    assert not summary_value(result.stdout, SummaryLine.RELEASE).startswith(
        NOT_CHECKED_PREFIX
    )


def test_steps_that_ran_do_not_run_again_where_nothing_was_installed(
    session_start_repository: ScratchRepository, tmp_path: Path
):
    """
    The playbook leaves out the look for what is missing, so the hook looks itself.
    """
    run_log = tmp_path / "interpreter-runs"
    result = run_with_playbook(
        session_start_repository,
        PlaybookSnippet.PACKAGE_INSTALL_SEEN,
        environment={
            **log_interpreter_runs(session_start_repository, run_log),
            SessionStartStepVariable.CHECKED_FILE: str(tmp_path / "never-made"),
        },
    )

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.DEPENDENCIES) == summary_message(
        SummaryMessage.DEPENDENCIES_ALREADY_INSTALLED,
        environment_directory(session_start_repository),
    )
    runs_of_the_steps = [
        run
        for run in TextFile(path=run_log).read().splitlines()
        if basstler.playbook.session_start.__name__ in run
    ]
    assert runs_of_the_steps == [f"-m {basstler.playbook.session_start.__name__}"]


@pytest.mark.parametrize("is_missing", [False, True])
def test_a_check_and_an_install_record_the_environment_complete(
    session_start_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    is_missing: bool,
):
    """
    The next session start then looks for nothing itself.
    """
    if is_missing:
        require_the_uninstallable(session_start_repository)
    stub_bin.install(executable_name=PackageManager.UV)
    record = Path(
        session_start_repository.configuration_value(
            variable_name=ConfigurationVariable.INSTALLED_DECLARATIONS_FILE
        )
    )
    record.unlink()

    result = publish_and_run(
        session_start_repository,
        environment={
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path()
        },
    )

    assert result.returncode == 0, result.stderr
    recorded = TextFile(path=record).read()
    session_start_repository.record_complete_package()
    assert recorded == TextFile(path=record).read()


def test_a_complete_environment_another_session_installs_into_is_not_called_complete(
    session_start_repository: ScratchRepository, running_shell_process_id: int
):
    """
    The record is of the environment before that install, so it is not relied on.
    """
    marker = Path(
        session_start_repository.configuration_value(
            variable_name=ConfigurationVariable.INSTALL_MARKER
        )
    )
    marker.parent.mkdir(parents=True)
    TextFile(path=marker).write(text=f"{running_shell_process_id}\n")

    result = run_with_playbook(
        session_start_repository,
        PlaybookSnippet.PACKAGE_STEPS,
        environment={ConfigurationVariable.INSTALL_WAIT_SECONDS: "0"},
    )

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.DEPENDENCIES) == summary_message(
        SummaryMessage.DEPENDENCIES_INSTALL_RUNNING,
        session_start_repository.configuration_value(
            variable_name=ConfigurationVariable.INSTALL_LOCK
        ),
    )


def test_a_failed_install_shows_no_credential_of_the_package_s_repository(
    session_start_repository: ScratchRepository, tmp_path: Path
):
    """
    The line names where the package comes from, which may hold a credential.
    """
    session_start_repository.detach_plugin_from_checkout()
    session_start_repository.release_plugin_as(version=SampleReleaseTag.OLDER.version)

    result = publish_and_run(
        session_start_repository,
        environment={
            ConfigurationVariable.REPOSITORY_URL: "https://user:secret@example.com/fork",
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: path_hiding_executables(
                tmp_path, PackageManager.PIP, PackageManager.UV
            ),
        },
    )

    assert result.returncode == 0, result.stderr
    assert "secret" not in result.stdout
    assert (
        f"git+https://***@example.com/fork@{SampleReleaseTag.OLDER} "
        in summary_value(result.stdout, SummaryLine.DEPENDENCIES)
    )


def test_marks_the_install_in_progress_only_while_it_runs(
    session_start_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    A setup check run during the install reads the marker to say "wait" rather than
    "missing", so it is there while the installer runs and gone once it returns.
    """
    require_the_uninstallable(session_start_repository)
    stub_bin.install(executable_name=PackageManager.UV)
    marker = Path(
        session_start_repository.configuration_value(
            variable_name=ConfigurationVariable.INSTALL_MARKER
        )
    )
    marker_during_install = tmp_path / "marker-during-install"

    result = publish_and_run(
        session_start_repository,
        environment={
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path(),
            StubVariable.UV_WATCHED_FILE: str(marker),
            StubVariable.UV_WATCHED_FILE_COPY: str(marker_during_install),
        },
    )

    assert result.returncode == 0, result.stderr
    assert TextFile(path=marker_during_install).read().strip().isdigit()
    assert not marker.exists()


def test_installs_the_package_with_uv_where_there_is_one(
    session_start_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    ``uv`` installs where there is one, since it runs no code of its own inside the
    environment's interpreter, however new that interpreter is.
    """
    require_the_uninstallable(session_start_repository)
    stub_bin.install(executable_name=PackageManager.UV)
    stub_bin.install(executable_name=PackageManager.PIP)
    install_log = tmp_path / "uv-calls"
    pip_log = tmp_path / "pip-calls"

    result = publish_and_run(
        session_start_repository,
        environment={
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path(),
            StubVariable.UV_CALL_LOG: str(install_log),
            StubVariable.PIP_CALL_LOG: str(pip_log),
        },
    )

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.DEPENDENCIES) == summary_message(
        SummaryMessage.DEPENDENCIES_INSTALLED,
        UNINSTALLABLE_REQUIREMENT,
        environment_directory(session_start_repository),
    )
    assert TextFile(path=install_log).read().splitlines() == [
        uv_installer_call(
            session_start_repository,
            **{
                SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path()
            },
        )
    ]
    assert not pip_log.exists()


def test_reports_a_failed_install_and_finishes_the_run(
    session_start_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    A failing install is reported and the rest of the run still happens.

    The guard the whole design turns on: an install that dies inside the hook takes
    everything after it down with it, and a session then starts with no notes, no plan
    and no explanation.
    """
    require_the_uninstallable(session_start_repository)
    stub_bin.install(executable_name=PackageManager.UV)

    result = publish_and_run(
        session_start_repository,
        environment={
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path(),
            StubVariable.UV_STATUS: "1",
        },
    )

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.DEPENDENCIES).startswith(
        summary_message(
            SummaryMessage.DEPENDENCIES_INSTALL_FAILED,
            UNINSTALLABLE_REQUIREMENT,
            environment_directory(session_start_repository),
            "",
            "",
        ).split(" - ")[0]
    )
    assert (
        session_start_repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
    ).exists()
    assert summary_value(result.stdout, SummaryLine.PERSONAL_NOTES) != ""


@pytest.mark.parametrize(
    "colour", [{}, {ColourVariable.FORCE_COLOUR: "1"}], ids=["plain", "colour forced"]
)
def test_a_failed_install_names_the_error_rather_than_the_hint_after_it(
    session_start_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    colour: Mapping[str, str],
):
    """
    The ``uv`` stub ends its error with a hint, as uv does.
    """
    require_the_uninstallable(session_start_repository)
    stub_bin.install(executable_name=PackageManager.UV)

    result = publish_and_run(
        session_start_repository,
        environment={
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path(),
            StubVariable.UV_STATUS: "1",
            **colour,
        },
    )

    reason = summary_value(result.stdout, SummaryLine.DEPENDENCIES).split(" - ")[1]
    assert reason.startswith("error: stub uv refused to install ")
    assert reason.endswith(" Caused by: stub uv was told to fail")


def test_names_the_install_lock_it_cannot_make(
    session_start_repository: ScratchRepository,
):
    """
    A file where the locks are kept refuses the lock as a read-only directory does.
    """
    lock = session_start_repository.configuration_value(
        variable_name=ConfigurationVariable.INSTALL_LOCK
    )
    lock_directory = Path(lock).parent
    lock_directory.parent.mkdir(parents=True, exist_ok=True)
    lock_directory.touch()

    result = publish_and_run(session_start_repository)

    assert result.returncode == 0, result.stderr
    assert lock in summary_value(result.stdout, SummaryLine.DEPENDENCIES)


def test_reports_that_it_could_not_check_when_the_declaration_will_not_parse(
    session_start_repository: ScratchRepository,
):
    """
    A declaration that cannot be read is reported as such rather than as an environment
    with nothing missing - which is what an empty answer means, and would install
    nothing while saying everything was already there.
    """
    TextFile(path=declaration_file(session_start_repository)).write(
        text="this is not toml\n"
    )

    result = publish_and_run(session_start_repository)

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.DEPENDENCIES) == summary_message(
        SummaryMessage.DEPENDENCIES_NOT_CHECKED
    )


def test_reports_a_missing_installer_without_failing(
    session_start_repository: ScratchRepository,
    tmp_path: Path,
):
    """
    No installer on PATH at all is the same case as one that fails: reported, and the
    run finishes.
    """
    require_the_uninstallable(session_start_repository)

    result = publish_and_run(
        session_start_repository,
        environment={
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: path_hiding_executables(
                tmp_path, PackageManager.PIP, PackageManager.UV
            )
        },
    )

    assert result.returncode == 0, result.stderr
    assert UNINSTALLABLE_REQUIREMENT in summary_value(
        result.stdout, SummaryLine.DEPENDENCIES
    )
    assert (
        session_start_repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
    ).exists()


def test_reinstalls_the_package_when_the_plugin_names_another_source(
    session_start_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    A plugin update names a new source for the package; the environment, installed from
    the old one, is installed into again so the hooks and the package stay one release.
    """
    TextFile(
        path=Path(
            session_start_repository.configuration_value(
                variable_name=ConfigurationVariable.INSTALLED_SOURCE_FILE
            )
        )
    ).write(text="an earlier release\n")
    stub_bin.install(executable_name=PackageManager.UV)
    call_log = tmp_path / "uv-calls"
    search_path = {
        SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path()
    }

    result = publish_and_run(
        session_start_repository,
        environment={**search_path, StubVariable.UV_CALL_LOG: str(call_log)},
    )

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.DEPENDENCIES) == summary_message(
        SummaryMessage.DEPENDENCIES_INSTALLED,
        package_source(session_start_repository),
        environment_directory(session_start_repository),
    )
    assert TextFile(path=call_log).read().splitlines() == [
        uv_installer_call(session_start_repository, **search_path)
    ]


class SampleReleaseTag(StrEnum):
    """
    Tags on the scratch repository standing in for the package's own.
    """

    OLDER = "v0.2.0"
    """
    A release before :attr:`LATEST`, whose minor part sorts after its as text.
    """

    LATEST = "v0.10.0"
    """
    The highest release.
    """

    PRERELEASE = "v1.0.0-rc1"
    """
    A tag past :attr:`LATEST` that is not a release.
    """

    NOT_A_RELEASE = "nightly"
    """
    A tag that names no version.
    """

    @property
    def version(self) -> str:
        """:return: The version a released plugin's manifest names for this tag."""
        return self.removeprefix(ReleaseVersion.tag_prefix)


class BasstlerBranch(StrEnum):
    """
    Branches of the package's own repository.
    """

    MAIN = "main"
    """
    The default branch, whose workflows a checkout runs.
    """


@pytest.fixture
def tagged_release_repository(session_start_repository: ScratchRepository) -> str:
    """
    :return: The scratch project, tagged with every :class:`SampleReleaseTag`, as the
        repository URL a released plugin installs its package from.
    """
    for tag in SampleReleaseTag:
        session_start_repository.run_git(GitSubcommand.TAG, tag)
    return str(session_start_repository.project_root)


# %% whose git identity the clone takes where the package lacks something


def run_as_a_colleague(
    repository: ScratchRepository,
    checked_file: Path,
    stub_bin: ExecutableStubDirectory,
    module_stub: DatasetLocation = DatasetLocation.GIT_IDENTITY_AFTER_AN_INSTALL_STUB,
) -> subprocess.CompletedProcess[str]:
    """
    Run the hook in a clone without an identity, whose notes record the owner's and a
    colleague's, as that colleague.

    :param repository: The fixture-built scratch repository.
    :param checked_file: What the package needs to tell whose session it is.
    :param stub_bin: Holds the ``uv`` that installs *checked_file*.
    :param module_stub: What stands in for the module telling whose session it is.
    :return: The finished session-start.sh process.
    """
    repository.replace_package_module(
        module=git_identity,
        stand_in=module_stub,
    )
    repository.record_complete_package()
    declare_playbook(repository, PlaybookSnippet.PACKAGE_STEPS)
    publish_notes(
        repository, {COLLEAGUE_IDENTITY_PATH: COLLEAGUE_IDENTITY.to_git_config_file()}
    )
    # Last, since a computer without an identity of its own could not commit the notes.
    repository.clear_local_git_identity()
    stub_bin.install(executable_name=PackageManager.UV)
    return run_session_start(
        repository,
        {
            **playbook_environment(),
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path(),
            StubVariable.UV_CALL_LOG: str(checked_file),
            SessionStartStepVariable.CHECKED_FILE: str(checked_file),
        },
    )


def test_a_colleague_s_identity_is_written_once_the_package_is_complete(
    session_start_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    The record wrongly says nothing is missing, so the package cannot tell whose session
    it is until the install at the end of the session start.
    """
    require_the_uninstallable(session_start_repository)

    result = run_as_a_colleague(
        session_start_repository, tmp_path / "uv-calls", stub_bin
    )

    assert result.returncode == 0, result.stderr
    assert session_start_repository.local_git_identity() == COLLEAGUE_IDENTITY
    assert summary_value(result.stdout, SummaryLine.GIT_IDENTITY) == summary_message(
        SummaryMessage.GIT_IDENTITY_WRITTEN,
        ScratchBranch.PERSONAL_NOTES,
        COLLEAGUE_IDENTITY_PATH.as_posix(),
        f"{COLLEAGUE_IDENTITY.name} <{COLLEAGUE_IDENTITY.email}>",
    )


def test_a_colleague_s_identity_is_written_once_another_session_completes_the_package(
    session_start_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    Nothing is left to install by the time the steps look, so this session installs
    nothing itself.
    """
    result = run_as_a_colleague(
        session_start_repository,
        tmp_path / "completed",
        stub_bin,
        module_stub=DatasetLocation.GIT_IDENTITY_FROM_ITS_SECOND_RUN_STUB,
    )

    assert result.returncode == 0, result.stderr
    assert session_start_repository.local_git_identity() == COLLEAGUE_IDENTITY


def test_no_identity_is_written_while_the_package_cannot_tell_whose_session_it_is(
    session_start_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    One written for the wrong person would stay.
    """
    result = run_as_a_colleague(
        session_start_repository, tmp_path / "never-made", stub_bin
    )

    assert result.returncode == 0, result.stderr
    assert session_start_repository.local_git_identity() is None
    assert summary_value(result.stdout, SummaryLine.GIT_IDENTITY) == summary_message(
        SummaryMessage.GIT_IDENTITY_NOT_CHECKED, git_identity.__name__
    )


# %% the release the package is installed at


def test_a_released_plugin_installs_the_package_at_its_own_release(
    session_start_repository: ScratchRepository, tagged_release_repository: str
):
    """
    The package comes from the plugin's own release, never the latest one, so the hooks
    never call the package with options from another release.
    """
    session_start_repository.detach_plugin_from_checkout()
    session_start_repository.release_plugin_as(version=SampleReleaseTag.OLDER.version)

    source = session_start_repository.configuration_output(
        command=ShellConfigurationFunction.BASSTLER_PACKAGE_SOURCE,
        **{ConfigurationVariable.REPOSITORY_URL: tagged_release_repository},
    ).strip()

    assert source == (
        f"{PluginManifest.from_this_plugin().name} @ "
        f"git+{tagged_release_repository}@{SampleReleaseTag.OLDER}"
    )


def test_a_plugin_naming_no_release_has_no_package_to_install(
    session_start_repository: ScratchRepository,
):
    """
    A plugin that is not a release, as one copied from the source tree, names no package
    of its own release, so nothing is guessed in its place.
    """
    session_start_repository.detach_plugin_from_checkout()

    with pytest.raises(subprocess.CalledProcessError):
        session_start_repository.configuration_output(
            command=ShellConfigurationFunction.BASSTLER_PACKAGE_SOURCE
        )


def test_a_workflow_runs_the_plugin_s_release(
    session_start_repository: ScratchRepository,
):
    """
    A workflow replaying for the session runs the same package, so it follows the
    plugin's release.
    """
    session_start_repository.detach_plugin_from_checkout()
    session_start_repository.release_plugin_as(version=SampleReleaseTag.OLDER.version)

    branch_or_tag = session_start_repository.configuration_output(
        command=ShellConfigurationFunction.BASSTLER_BRANCH_OR_TAG
    ).strip()

    assert branch_or_tag == SampleReleaseTag.OLDER


def test_a_workflow_runs_the_default_branch_for_a_checkout(
    session_start_repository: ScratchRepository,
):
    """
    A checkout's plugin names no release, and runs the default branch's workflows.
    """
    branch_or_tag = session_start_repository.configuration_output(
        command=ShellConfigurationFunction.BASSTLER_BRANCH_OR_TAG
    ).strip()

    assert branch_or_tag == BasstlerBranch.MAIN


def test_a_workflow_has_no_release_to_run_for_a_plugin_naming_none(
    session_start_repository: ScratchRepository,
):
    """
    Outside a checkout, a plugin naming no release has no package for a workflow to run.
    """
    session_start_repository.detach_plugin_from_checkout()

    with pytest.raises(subprocess.CalledProcessError):
        session_start_repository.configuration_output(
            command=ShellConfigurationFunction.BASSTLER_BRANCH_OR_TAG
        )


def test_a_session_start_installs_nothing_for_a_plugin_naming_no_release(
    session_start_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    Session start says the plugin names no release instead of installing a package of
    some other release for it.
    """
    session_start_repository.detach_plugin_from_checkout()
    stub_bin.install(executable_name=PackageManager.PIP)
    call_log = tmp_path / "pip-calls"

    result = publish_and_run(
        session_start_repository,
        environment={
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of(
                search_path=path_hiding_executables(tmp_path, PackageManager.UV)
            ),
            StubVariable.PIP_CALL_LOG: str(call_log),
        },
    )

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.DEPENDENCIES) == summary_message(
        SummaryMessage.DEPENDENCIES_RELEASE_NOT_NAMED,
        BashPath(path=session_start_repository.plugin_root).text,
    )
    assert not call_log.exists()


# %% a plugin of another release than the installed package


def install_latest_release_for_another_plugin(
    repository: ScratchRepository, release_repository: str
) -> None:
    """
    Install the package, outside a checkout, at :attr:`SampleReleaseTag.LATEST` for a
    plugin of that release, then make the plugin running now one of
    :attr:`SampleReleaseTag.OLDER`, as when a sync leaves an older copy that the session
    still runs.

    :param repository: The fixture-built scratch repository.
    :param release_repository: The repository standing in for the package's own.
    """
    repository.detach_plugin_from_checkout()
    repository.release_plugin_as(version=SampleReleaseTag.LATEST.version)
    repository.install_package_environment(
        **{ConfigurationVariable.REPOSITORY_URL: release_repository}
    )
    repository.release_plugin_as(version=SampleReleaseTag.OLDER.version)


def ready_package(
    repository: ScratchRepository,
    release_repository: str,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
    **stub_environment: str,
) -> Path:
    """
    Ready the package as a hook does, with ``uv`` stubbed.

    :param repository: The fixture-built scratch repository.
    :param release_repository: The repository standing in for the package's own.
    :param stub_bin: The directory of stub executables.
    :param tmp_path: The test's scratch directory.
    :param stub_environment: Variables that steer the stubs.
    :return: The file the ``uv`` stub logs each invocation to.
    """
    stub_bin.install(executable_name=PackageManager.UV)
    call_log = tmp_path / "uv-calls"
    repository.configuration_output(
        command=ShellConfigurationFunction.READY_BASSTLER_PYTHON,
        **release_overrides(release_repository, stub_bin),
        **{StubVariable.UV_CALL_LOG: str(call_log)},
        **stub_environment,
    )
    return call_log


def release_overrides(
    release_repository: str, stub_bin: ExecutableStubDirectory
) -> dict[str, str]:
    """
    :param release_repository: The repository standing in for the package's own.
    :param stub_bin: The directory of stub executables, holding the ``uv`` stub.
    :return: The variables a hook readying a release's package runs with.
    """
    return {
        ConfigurationVariable.REPOSITORY_URL: release_repository,
        SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path(),
    }


def test_a_hook_of_an_older_release_reinstalls_the_package_at_that_release(
    session_start_repository: ScratchRepository,
    tagged_release_repository: str,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    The reported case: an older plugin copy ran against the latest release's package,
    which no longer accepted an option its hooks pass. A hook readies the package at
    its own plugin's release instead.
    """
    install_latest_release_for_another_plugin(
        session_start_repository, tagged_release_repository
    )
    session_start_repository.install_hook_scripts(
        PluginLocation.ENTRY_POINT_SCRIPT.name
    )

    call_log = ready_package(
        session_start_repository, tagged_release_repository, stub_bin, tmp_path
    )

    assert TextFile(path=call_log).read().splitlines() == [
        pypi_install_call(session_start_repository, SampleReleaseTag.OLDER)
    ]


# %% the package comes from PyPI at the plugin's release


def pypi_install_call(repository: ScratchRepository, release: SampleReleaseTag) -> str:
    """
    :param repository: The fixture-built scratch repository.
    :param release: The release the plugin names.
    :return: The arguments ``uv`` is expected to install the release from PyPI with.
    """
    interpreter = repository.configuration_value(
        variable_name=ConfigurationVariable.ENVIRONMENT_INTERPRETER
    )
    return f"pip install --python {interpreter} basstler=={release.version}"


def ready_package_of_an_older_plugin(
    repository: ScratchRepository,
    release_repository: str,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
    **stub_environment: str,
) -> list[str]:
    """
    Ready the package for an older plugin than the one it was installed for.

    :return: The invocations ``uv`` received, in order.
    """
    install_latest_release_for_another_plugin(repository, release_repository)
    repository.install_hook_scripts(PluginLocation.ENTRY_POINT_SCRIPT.name)
    call_log = ready_package(
        repository, release_repository, stub_bin, tmp_path, **stub_environment
    )
    return TextFile(path=call_log).read().splitlines()


def test_a_release_pypi_does_not_have_is_installed_from_a_clone_of_its_tag(
    session_start_repository: ScratchRepository,
    tagged_release_repository: str,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    The plugin branch moves with the tag, before the files reach PyPI, and PyPI may be
    out of reach; the release is then installed from its tag's lock instead.
    """
    calls = ready_package_of_an_older_plugin(
        session_start_repository,
        tagged_release_repository,
        stub_bin,
        tmp_path,
        **{StubVariable.UV_PIP_STATUS: "1"},
    )

    overrides = release_overrides(tagged_release_repository, stub_bin)
    assert calls == [
        pypi_install_call(session_start_repository, SampleReleaseTag.OLDER),
        uv_installer_call(session_start_repository, **overrides),
    ]
    clone = session_start_repository.configuration_output(
        command=f"{ShellConfigurationFunction.BASSTLER_INSTALL_COMMAND}; "
        f'printf "%s" "${{{ConfigurationVariable.WORKSPACE}}}"',
        **overrides,
    )
    assert (
        session_start_repository.run_git(
            GitSubcommand.REVISION_PARSE, SymbolicReference.HEAD, cwd=Path(clone)
        ).stdout
        == session_start_repository.run_git(
            GitSubcommand.REVISION_PARSE,
            f"{SampleReleaseTag.OLDER}{RevisionSuffix.COMMIT}",
        ).stdout
    )


@pytest.mark.parametrize("start", GitStart)
@pytest.mark.parametrize("is_linked", [True, False])
def test_the_clone_of_a_release_works_in_its_own_repository(
    session_start_repository: ScratchRepository,
    tagged_release_repository: str,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
    is_linked: bool,
    start: GitStart,
):
    """
    The release is installed as it was tagged, and the checkout is left as it was,
    whatever git's environment names.
    """
    install_latest_release_for_another_plugin(
        session_start_repository, tagged_release_repository
    )
    repository = session_start_repository
    if is_linked:
        repository = replace(
            session_start_repository,
            project_root=add_linked_worktree(
                checkout=session_start_repository.project_root, branch="linked"
            ),
        )
    repository.write(relative_path="staged-file", content="not committed yet\n")
    repository.run_git(GitSubcommand.ADD, "staged-file")
    state = CheckoutState.read(checkout=repository.project_root)
    workspace_changes = tmp_path / "workspace-changes"

    ready_package(
        repository,
        tagged_release_repository,
        stub_bin,
        tmp_path,
        **{
            StubVariable.UV_PIP_STATUS: "1",
            StubVariable.UV_WORKSPACE_CHANGES: str(workspace_changes),
        },
        **start.variables(checkout=repository.project_root),
    )

    assert CheckoutState.read(checkout=repository.project_root) == state
    assert TextFile(path=workspace_changes).read() == ""


def test_a_release_that_does_not_load_once_installed_from_pypi_is_installed_from_its_tag(
    session_start_repository: ScratchRepository,
    tagged_release_repository: str,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    The environment is used only once the package runs; one that was installed but
    cannot run is replaced by the install from the tag's lock.
    """
    calls = ready_package_of_an_older_plugin(
        session_start_repository,
        tagged_release_repository,
        stub_bin,
        tmp_path,
        **{StubVariable.UV_PIP_BREAKS_ENVIRONMENT: "1"},
    )

    overrides = release_overrides(tagged_release_repository, stub_bin)
    assert calls == [
        pypi_install_call(session_start_repository, SampleReleaseTag.OLDER),
        uv_installer_call(session_start_repository, **overrides),
    ]


def test_an_unchanged_plugin_keeps_the_package_installed_for_it(
    session_start_repository: ScratchRepository,
    tagged_release_repository: str,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    A hook running with the plugin the package was installed for installs nothing,
    whatever was released since.
    """
    session_start_repository.detach_plugin_from_checkout()
    session_start_repository.release_plugin_as(version=SampleReleaseTag.OLDER.version)
    session_start_repository.install_package_environment(
        **{ConfigurationVariable.REPOSITORY_URL: tagged_release_repository}
    )

    call_log = ready_package(
        session_start_repository, tagged_release_repository, stub_bin, tmp_path
    )

    assert not call_log.exists()


def test_a_hook_of_a_plugin_naming_no_release_stops(
    session_start_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    A hook readying the package for a plugin naming no release stops rather than running
    against a package of some other release.
    """
    session_start_repository.install_package_environment()
    session_start_repository.detach_plugin_from_checkout()

    with pytest.raises(subprocess.CalledProcessError):
        ready_package(
            session_start_repository,
            session_start_repository.configuration_value(
                variable_name=ConfigurationVariable.REPOSITORY_URL
            ),
            stub_bin,
            tmp_path,
        )


def release_row(repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch) -> str:
    """
    :param repository: The fixture-built scratch repository.
    :param monkeypatch: Names its plugin as the one the session runs.
    :return: What the release row says of that plugin and the installed package.
    """
    monkeypatch.setenv(BasstlerVariable.PLUGIN_ROOT, str(repository.plugin_root))
    return ReleaseComparison().run(project_root=repository.project_root).line


def test_a_package_of_another_release_is_named_on_the_release_line(
    session_start_repository: ScratchRepository,
    tagged_release_repository: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    When the install fails, the package left in place is another release than the
    plugin's, and the summary says so rather than leaving the hooks to fail on it.
    """
    install_latest_release_for_another_plugin(
        session_start_repository, tagged_release_repository
    )

    result = run_with_playbook(
        session_start_repository,
        PlaybookSnippet.PACKAGE_STEPS,
        environment={
            ConfigurationVariable.REPOSITORY_URL: tagged_release_repository,
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: path_hiding_executables(
                tmp_path, PackageManager.PIP, PackageManager.UV
            ),
        },
    )

    assert result.returncode == 0, result.stderr
    row = summary_value(result.stdout, SummaryLine.RELEASE)
    monkeypatch.setenv(ConfigurationVariable.REPOSITORY_URL, tagged_release_repository)
    assert row == release_row(session_start_repository, monkeypatch)
    package_source = session_start_repository.configuration_output(
        command=ShellConfigurationFunction.BASSTLER_PACKAGE_SOURCE
    ).strip()
    assert row.endswith(f"install '{package_source}'")


def test_a_package_of_the_plugin_s_release_is_named_on_the_release_line(
    session_start_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    The plugin and the package being one release is said too, naming that release.
    """
    session_start_repository.detach_plugin_from_checkout()
    installed_version = version(PackageLocation.DIRECTORY.value.name)
    session_start_repository.release_plugin_as(version=installed_version)
    session_start_repository.install_package_environment()

    result = run_with_playbook(session_start_repository, PlaybookSnippet.PACKAGE_STEPS)

    assert result.returncode == 0, result.stderr
    row = summary_value(result.stdout, SummaryLine.RELEASE)
    assert row == release_row(session_start_repository, monkeypatch)
    assert row.endswith(f" {ReleaseVersion.tag_prefix}{installed_version}")


def test_tells_the_session_where_the_plugin_is(
    session_start_repository: ScratchRepository, tmp_path: Path
):
    """
    Only a hook is told where the plugin is; the commands a session runs afterwards
    learn it from the file Claude Code reads exported variables from.
    """
    environment_file = tmp_path / "session-environment"

    publish_and_run(
        session_start_repository,
        environment={ScrubbedEnvironmentPrefix.ENVIRONMENT_FILE: str(environment_file)},
    )

    exported = subprocess.run(
        Bash.locate(environment=os.environ).command(
            "-c",
            f'source "$0" && printf "%s" "${{{BasstlerVariable.PLUGIN_ROOT}}}"',
            environment_file,
        ),
        capture_output=True,
        encoding="utf-8",
        check=True,
    ).stdout
    assert exported == BashPath(path=session_start_repository.plugin_root).text


def test_a_later_command_finds_the_plugin_after_its_directory_is_renamed(
    session_start_repository: ScratchRepository, tmp_path: Path
):
    """
    Claude Code replaces a synced plugin's directory with a renamed sibling while the
    session runs, so the path the hook exported no longer exists; the commands the
    session runs afterwards find the renamed directory.
    """
    environment_file = tmp_path / "session-environment"
    publish_and_run(
        session_start_repository,
        environment={ScrubbedEnvironmentPrefix.ENVIRONMENT_FILE: str(environment_file)},
    )
    plugin_root = session_start_repository.plugin_root
    renamed = plugin_root.rename(plugin_root.with_name(f"{plugin_root.name}~g2"))

    exported = subprocess.run(
        Bash.locate(environment=os.environ).command(
            "-c",
            f'source "$0" && printf "%s" "${{{BasstlerVariable.PLUGIN_ROOT}}}"',
            environment_file,
        ),
        capture_output=True,
        encoding="utf-8",
        check=True,
    ).stdout
    assert exported == BashPath(path=renamed).text


def test_tells_the_session_which_interpreter_runs_the_package(
    session_start_repository: ScratchRepository, tmp_path: Path
):
    """
    The commands a session runs afterwards learn the package's interpreter from the
    same file, so a skill's module call works without sourcing the configuration.
    """
    environment_file = tmp_path / "session-environment"

    publish_and_run(
        session_start_repository,
        environment={ScrubbedEnvironmentPrefix.ENVIRONMENT_FILE: str(environment_file)},
    )

    exported = subprocess.run(
        Bash.locate(environment=os.environ).command(
            "-c",
            f'source "$0" && printf "%s" "${{{SiteBasstlerVariable.PYTHON}}}"',
            environment_file,
        ),
        capture_output=True,
        encoding="utf-8",
        check=True,
    ).stdout
    assert exported == session_start_repository.configuration_value(
        variable_name=ConfigurationVariable.PYTHON
    )


# %% creating the package's environment


def without_an_environment(repository: ScratchRepository) -> ScratchRepository:
    """
    Take the package's environment away, as on a clone no session start has set up.

    :param repository: The fixture-built scratch repository.
    :return: The same repository.
    """
    DirectoryTree(root=Path(environment_directory(repository))).remove()
    return repository


def test_creates_the_environment_with_uv_and_installs_the_package_into_it(
    session_start_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    A clone with no environment gets one from ``uv``, asked for an interpreter the
    package supports, with the package installed into it by ``uv`` too.
    """
    without_an_environment(session_start_repository)
    stub_bin.install(executable_name=PackageManager.UV)
    stub_bin.install(executable_name=PackageManager.PIP)
    environment_log = tmp_path / "uv-calls"
    install_log = tmp_path / "pip-calls"

    result = publish_and_run(
        session_start_repository,
        environment={
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path(),
            StubVariable.UV_CALL_LOG: str(environment_log),
            StubVariable.UV_PYTHON: sys.executable,
            StubVariable.PIP_CALL_LOG: str(install_log),
        },
    )

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.DEPENDENCIES) == summary_message(
        SummaryMessage.DEPENDENCIES_ENVIRONMENT_CREATED,
        environment_directory(session_start_repository),
        package_source(session_start_repository),
    )
    assert TextFile(path=environment_log).read().splitlines() == [
        environment_call(session_start_repository),
        uv_installer_call(
            session_start_repository,
            **{
                SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path()
            },
        ),
    ]
    assert not install_log.exists()


def path_without_a_supported_interpreter(mirror_parent: Path) -> str:
    """
    :param mirror_parent: Where to build the mirror directories.
    :return: A ``PATH`` offering neither ``uv`` nor any interpreter the environment could
        be created from, as on a machine whose only interpreter is too old.
    """
    return path_hiding_executables(
        mirror_parent,
        PackageManager.UV,
        LAUNCHER,
        *(
            f"python{version}"
            for version in configuration_value(
                ConfigurationVariable.PYTHON_VERSIONS
            ).split()
        ),
    )


LAUNCHER = "py"
"""
The Windows launcher, which runs an installed interpreter by its version.
"""


def installed_uv_directory(repository: ScratchRepository) -> Path:
    """
    :param repository: The fixture-built scratch repository.
    :return: Where the session start installs ``uv`` for itself.
    """
    return Path(
        repository.configuration_value(variable_name=ConfigurationVariable.UV_DIRECTORY)
    )


def test_installs_uv_when_no_supported_interpreter_is_on_the_path(
    session_start_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    A machine with no ``uv`` and only an interpreter too old for the package still gets
    an environment: ``uv`` is installed with the ``pip`` there is, and fetches one.
    """
    without_an_environment(session_start_repository)
    stub_bin.install(executable_name=PackageManager.PIP)
    install_log = tmp_path / "pip-calls"
    environment_log = tmp_path / "uv-calls"
    search_path = {
        SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of(
            search_path=path_without_a_supported_interpreter(tmp_path)
        )
    }

    result = publish_and_run(
        session_start_repository,
        environment={
            **search_path,
            StubVariable.PIP_CALL_LOG: str(install_log),
            StubVariable.PIP_INSTALLED_UV: str(
                ExecutableStubDirectory.stub_for(executable_name=PackageManager.UV)
            ),
            StubVariable.UV_CALL_LOG: str(environment_log),
            StubVariable.UV_PYTHON: sys.executable,
        },
    )

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.DEPENDENCIES) == summary_message(
        SummaryMessage.DEPENDENCIES_ENVIRONMENT_CREATED,
        environment_directory(session_start_repository),
        package_source(session_start_repository),
    )
    assert TextFile(path=install_log).read().splitlines() == [
        "install --target "
        f"{session_start_repository.configuration_value(variable_name=ConfigurationVariable.UV_DIRECTORY)} "
        f"{PackageManager.UV}"
    ]
    assert TextFile(path=environment_log).read().splitlines() == [
        environment_call(session_start_repository),
        uv_installer_call(session_start_repository, **search_path),
    ]


def test_installs_uv_with_the_pip_of_an_interpreter_found_by_name(
    session_start_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    Without ``uv``, the newest supported interpreter on the path installs it, so a
    machine with only a supported Python and its pip still gets an environment.
    """
    without_an_environment(session_start_repository)
    newest = configuration_value(ConfigurationVariable.PYTHON_VERSIONS).split()[0]
    stub_bin.install(executable_name=f"python{newest}")
    stub_bin.install(executable_name=PackageManager.PIP)
    install_log = tmp_path / "pip-calls"
    environment_log = tmp_path / "uv-calls"
    search_path = {
        SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of(
            search_path=path_without_a_supported_interpreter(tmp_path)
        )
    }

    result = publish_and_run(
        session_start_repository,
        environment={
            **search_path,
            StubVariable.PIP_CALL_LOG: str(install_log),
            StubVariable.PIP_INSTALLED_UV: str(
                ExecutableStubDirectory.stub_for(executable_name=PackageManager.UV)
            ),
            StubVariable.UV_CALL_LOG: str(environment_log),
            StubVariable.UV_PYTHON: sys.executable,
        },
    )

    assert result.returncode == 0, result.stderr
    assert TextFile(path=install_log).read().splitlines() == [
        "install --target "
        f"{session_start_repository.configuration_value(variable_name=ConfigurationVariable.UV_DIRECTORY)} "
        f"{PackageManager.UV}"
    ]
    assert TextFile(path=environment_log).read().splitlines() == [
        environment_call(session_start_repository),
        uv_installer_call(session_start_repository, **search_path),
    ]


def test_reuses_the_uv_it_installed_before(
    session_start_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    The ``uv`` a session start installed is used again rather than installed again.
    """
    without_an_environment(session_start_repository)
    stub_bin.install(executable_name=PackageManager.PIP)
    installed_uv = (
        installed_uv_directory(session_start_repository) / "bin" / PackageManager.UV
    )
    installed_uv.parent.mkdir(parents=True)
    shutil.copy(
        ExecutableStubDirectory.stub_for(executable_name=PackageManager.UV),
        installed_uv,
    )
    installed_uv.chmod(FileMode.EXECUTABLE)
    pip_log = tmp_path / "pip-calls"
    uv_log = tmp_path / "uv-calls"
    search_path = {
        SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of(
            search_path=path_without_a_supported_interpreter(tmp_path)
        )
    }

    result = publish_and_run(
        session_start_repository,
        environment={
            **search_path,
            StubVariable.PIP_CALL_LOG: str(pip_log),
            StubVariable.UV_CALL_LOG: str(uv_log),
            StubVariable.UV_PYTHON: sys.executable,
        },
    )

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.DEPENDENCIES) == summary_message(
        SummaryMessage.DEPENDENCIES_ENVIRONMENT_CREATED,
        environment_directory(session_start_repository),
        package_source(session_start_repository),
    )
    assert TextFile(path=uv_log).read().splitlines() == [
        environment_call(session_start_repository),
        uv_installer_call(session_start_repository, **search_path),
    ]
    assert not pip_log.exists()


def test_reports_uv_it_could_not_install_and_finishes_the_run(
    session_start_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    With no supported interpreter and no way to install ``uv`` - no network, no ``pip``
    - the environment is reported as not created, and the run carries on.
    """
    without_an_environment(session_start_repository)
    stub_bin.install(executable_name=PackageManager.PIP)

    result = publish_and_run(
        session_start_repository,
        environment={
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of(
                search_path=path_without_a_supported_interpreter(tmp_path)
            ),
            StubVariable.PIP_STATUS: "1",
        },
    )

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.DEPENDENCIES).startswith(
        summary_message(
            SummaryMessage.DEPENDENCIES_ENVIRONMENT_NOT_CREATED,
            environment_directory(session_start_repository),
            "",
        ).split(" - ")[0]
    )
    assert not Path(environment_interpreter(session_start_repository)).exists()
    assert (
        session_start_repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
    ).exists()


def test_reports_an_environment_it_could_not_create_and_finishes_the_run(
    session_start_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
):
    """
    An environment that cannot be made - no supported interpreter, no network for
    ``uv`` to fetch one - is reported, nothing is installed, and the run carries on.
    """
    without_an_environment(session_start_repository)
    stub_bin.install(executable_name=PackageManager.UV)

    result = publish_and_run(
        session_start_repository,
        environment={
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path(),
            StubVariable.UV_STATUS: "1",
        },
    )

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.DEPENDENCIES).startswith(
        summary_message(
            SummaryMessage.DEPENDENCIES_ENVIRONMENT_NOT_CREATED,
            environment_directory(session_start_repository),
            "",
        ).split(" - ")[0]
    )
    assert not Path(environment_interpreter(session_start_repository)).exists()
    assert (
        session_start_repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
    ).exists()


@pytest.mark.parametrize(
    "colour", [{}, {ColourVariable.FORCE_COLOUR: "1"}], ids=["plain", "colour forced"]
)
def test_an_environment_not_created_names_the_error_rather_than_the_hint_after_it(
    session_start_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    colour: Mapping[str, str],
):
    """
    Without the Python basstler needs, uv names it first and ends with a hint.
    """
    without_an_environment(session_start_repository)
    stub_bin.install(executable_name=PackageManager.UV)

    result = publish_and_run(
        session_start_repository,
        environment={
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path(),
            StubVariable.UV_STATUS: "1",
            **colour,
        },
    )

    python_requirement = session_start_repository.configuration_value(
        variable_name=ConfigurationVariable.PYTHON_REQUIREMENT
    )
    assert summary_value(result.stdout, SummaryLine.DEPENDENCIES) == summary_message(
        SummaryMessage.DEPENDENCIES_ENVIRONMENT_NOT_CREATED,
        environment_directory(session_start_repository),
        f"error: stub uv found no interpreter satisfying {python_requirement}",
        python_requirement,
    )


# %% finding the environment's interpreter


def test_runs_the_package_with_the_interpreter_of_a_windows_environment(
    session_start_repository: ScratchRepository,
):
    """
    An environment laid out as Windows lays it out is found, rather than passed over for
    ``python3``.
    """
    without_an_environment(session_start_repository)
    write_interpreter_wrapper(
        Path(environment_directory(session_start_repository))
        / EnvironmentInterpreterLayout.WINDOWS
    )

    assert session_start_repository.configuration_value(
        variable_name=ConfigurationVariable.PYTHON
    ) == (
        f"{environment_directory(session_start_repository)}"
        f"/{EnvironmentInterpreterLayout.WINDOWS}"
    )


# %% how often a session start starts Python

SESSION_START_PYTHON_STARTS = 3
"""
How many times a session start of a set up clone runs the package's interpreter.
"""


def test_a_session_start_starts_python_exactly_as_often_as_budgeted(
    session_start_repository: ScratchRepository, tmp_path: Path
):
    """
    Each start-up costs every session and every test of a hook a few tenths of a second,
    so a new one fails here rather than slowing them unnoticed.
    """
    run_log = tmp_path / "interpreter-runs"

    result = publish_and_run(
        session_start_repository,
        environment=log_interpreter_runs(session_start_repository, run_log),
    )

    assert result.returncode == 0, result.stderr
    runs = TextFile(path=run_log).read().splitlines()
    assert len(runs) == SESSION_START_PYTHON_STARTS, runs


# %% the site's repository

SITE_URL = "https://owner.github.io/site/"

HUB_FILE = (
    f"site_url: {SITE_URL}\nregistry: owner/registry\nrepositories:\n- owner/registry\n"
)


def test_what_is_said_of_the_site_s_repository_is_listed_below_the_plan_site(
    session_start_repository: ScratchRepository,
):
    """
    The notes name a site whose repository cannot be told, so every step fails before
    it asks GitHub anything.
    """
    declare_playbook(session_start_repository, PlaybookSnippet.SITE_REPOSITORY_STEPS)
    unreadable_workflow = "not a workflow"

    result = publish_and_run(
        session_start_repository,
        {
            SiteProjectLocation.PLAN_HUB: HUB_FILE,
            SiteWorkflowLocation.PLAN_SITE_DISPATCH: unreadable_workflow,
        },
    )

    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    (site_row,) = (
        row
        for row, line in enumerate(lines)
        if line.startswith(f"  {SummaryLine.PLAN_SITE}:")
    )
    access, workflow, removal = lines[site_row + 1 : site_row + 4]
    with pytest.raises(TypeError) as untold:
        site_repository.SiteRepository.from_dispatch_workflow(
            workflow_text=unreadable_workflow
        )
    failure = SummaryRow.from_failure(
        summary_label=SiteAccessCheck.summary_label, error=untold.value
    )
    assert access == f"    {failure.summary_label}: {failure.line}"
    for line, step in ((workflow, SiteWorkflowUpdate), (removal, MergeWorkflowCleanup)):
        failure = SummaryRow.from_failure(
            summary_label=step.summary_label,
            error=untold.value,
            retry_command=step.retry_command,
        )
        assert line == f"    {failure.summary_label}: {failure.line}"
    for listed, step in (
        (access, SiteAccessCheck),
        (workflow, SiteWorkflowUpdate),
        (removal, MergeWorkflowCleanup),
    ):
        assert [line for line in lines if f"{step.summary_label}:" in line] == [listed]


def test_a_row_listed_below_the_plan_site_stands_alone_without_it(
    session_start_repository: ScratchRepository,
):
    """
    A project's own playbook may check the site's access without naming its page.
    """
    declare_playbook(session_start_repository, PlaybookSnippet.SITE_ACCESS_ALONE)

    result = publish_and_run(
        session_start_repository,
        {
            SiteProjectLocation.PLAN_HUB: HUB_FILE,
            SiteWorkflowLocation.PLAN_SITE_DISPATCH: "not a workflow",
        },
    )

    assert result.returncode == 0, result.stderr
    assert f"  {SummaryLine.PLAN_SITE}:" not in result.stdout
    assert summary_value(result.stdout, SiteAccessCheck.summary_label).startswith(
        NOT_CHECKED_PREFIX
    )


# %% the local site's service


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_the_local_service_s_move_is_listed_below_the_plan_site(
    session_start_repository: ScratchRepository, tmp_path: Path
):
    """
    A session start moves the service of an older release, and says so where the summary
    names the plan site, not on a row of its own.
    """
    older, session_release = (
        ReleaseVersion(major=4, minor=7, patch=0),
        ReleaseVersion(major=4, minor=8, patch=0),
    )
    write_installed_release(tmp_path / "installed", Distribution.HUB, session_release)
    user = session_start_repository.layout_variables
    SystemdUserService.from_current_user(
        command=ServeSettings().service_command(), release=older, environment=user
    ).write_definition()
    stubs = ExecutableStubDirectory.create(parent=tmp_path)
    stubs.install(executable_name=SystemdUserService.controller)

    result = publish_and_run(
        session_start_repository,
        environment={
            PythonVariable.IMPORT_PATH: str(tmp_path / "installed"),
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stubs.ahead_of_inherited_path(),
            ServiceControllerStubVariable.CALL_LOG: str(tmp_path / "systemctl.log"),
        },
    )

    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    site_row = lines.index(
        SummaryRow(
            summary_label=SummaryLine.PLAN_SITE,
            line=SessionPageLine.NOT_REGISTERED.format(
                branch_name=ScratchBranch.PERSONAL_NOTES
            ),
        ).rendered
    )
    assert lines[site_row + 1].startswith(
        f"    moved the local site's service from {older} to {session_release}, "
    )
    assert SystemdUserService.installed_for_current_user(environment=user).release == (
        session_release
    )


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_local_service_that_cannot_be_read_is_named_below_the_plan_site(
    session_start_repository: ScratchRepository, tmp_path: Path
):
    """
    Listed below another row, a line saying nothing was checked says of what.
    """
    write_installed_release(
        tmp_path / "installed",
        Distribution.HUB,
        ReleaseVersion(major=4, minor=8, patch=0),
    )
    unit = SystemdUserService.from_current_user(
        command=ServeSettings().service_command(),
        environment=session_start_repository.layout_variables,
    )
    unit.unit_directory.mkdir(parents=True)
    TextFile(path=unit.unit_path).write(text="ExecStart=python\n")

    result = publish_and_run(
        session_start_repository,
        environment={PythonVariable.IMPORT_PATH: str(tmp_path / "installed")},
    )

    assert result.returncode == 0, result.stderr
    assert (
        f"\n    {LocalServiceUpdate.summary_label}: {NOT_CHECKED_PREFIX}"
        in result.stdout
    )


# %% the playbook's session-start steps


def playbook_environment() -> dict[str, str]:
    """
    :return: The variables a hook needs to import a project's playbook module.
    """
    return {
        # Native text: the hook runs through Git Bash, which reads D:/a/x in this path
        # list as two POSIX paths, D and /a/x.
        PythonVariable.IMPORT_PATH: os.fspath(
            Path(basstler_testing.__file__).parent.parent
        )
    }


def run_with_playbook(
    repository: ScratchRepository,
    playbook_directory: PlaybookSnippet,
    environment: Mapping[str, str] | None = None,
    notes_branch_files: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """
    Give the project the playbook module in *playbook_directory*, then run the hook.

    :param repository: The fixture-built scratch repository.
    :param playbook_directory: The snippet whose playbook module the project declares.
    :param environment: Variables to set for this run.
    :param notes_branch_files: Extra files of the notes branch, as
        :func:`publish_and_run` takes them.
    :return: The finished session-start.sh process.
    """
    declare_playbook(repository, playbook_directory)
    return publish_and_run(
        repository,
        notes_branch_files,
        environment={**playbook_environment(), **(environment or {})},
    )


def test_the_rows_of_the_playbook_s_steps_are_in_the_summary(
    session_start_repository: ScratchRepository,
):
    """
    A step the project's playbook declares reports its row among the summary's lines.
    """
    result = run_with_playbook(
        session_start_repository, PlaybookSnippet.SESSION_START_CHECK
    )

    assert result.returncode == 0, result.stderr
    (check,) = (
        PlaybookFile(project_root=session_start_repository.project_root)
        .read()
        .components
    )
    assert SummaryRow(summary_label=check.summary_label, line=check.line).rendered in (
        result.stdout.splitlines()
    )


def test_a_git_network_command_of_a_step_has_a_total_limit(
    session_start_repository: ScratchRepository,
):
    """
    So one slow download does not cost the other steps their rows.
    """
    result = run_with_playbook(
        session_start_repository, PlaybookSnippet.GIT_NETWORK_LIMIT
    )

    (check,) = (
        PlaybookFile(project_root=session_start_repository.project_root)
        .read()
        .components
    )
    assert SummaryRow(
        summary_label=check.summary_label, line=str(NETWORK_TIMEOUT)
    ).rendered in (result.stdout.splitlines())


def test_the_steps_bringing_things_up_to_date_run_before_the_setup_check(
    session_start_repository: ScratchRepository,
):
    """
    The fork's Action is brought to the session's release first, so the setup check
    finds nothing wrong with it.
    """
    session_start_repository.write(
        relative_path=ProjectLocation.PROJECT_STACK_CONFIGURATION,
        content=TextFile(path=DatasetLocation.SCRATCH_FORK_STACK_CONFIGURATION).read(),
    )
    session_start_repository.configuration_output(
        command=f'"${{BASSTLER_PYTHON}}" -m {basstler.upstream_reviews.action.__name__} '
        '--remote "${NOTES_REMOTE}" install --branch-or-tag v0.0.1'
    )

    result = run_with_playbook(
        session_start_repository, PlaybookSnippet.SESSION_START_UPDATES
    )

    assert result.returncode == 0, result.stderr
    assert "v0.0.1" in summary_value(result.stdout, SummaryLine.UPSTREAM_REVIEWS_ACTION)
    assert f"    {SetupCheckName.UPSTREAM_REVIEWS_ACTION}: " not in result.stdout


def test_every_step_s_row_stands_in_its_place_in_the_summary(
    session_start_repository: ScratchRepository,
):
    """
    The steps run in another order than the summary lists them in.
    """
    result = run_with_playbook(
        session_start_repository, PlaybookSnippet.SESSION_START_UPDATES
    )

    assert result.returncode == 0, result.stderr
    labels = [
        line.strip().partition(":")[0]
        for line in result.stdout.splitlines()
        if line.startswith("  ") and not line.startswith("   ")
    ]
    assert labels[labels.index(SummaryLine.PLAN_SITE) :] == [
        SummaryLine.PLAN_SITE,
        SummaryLine.DEFAULT_BRANCH,
        SummaryLine.GIT_IDENTITY,
        SummaryLine.DEPENDENCIES,
        SummaryLine.RELEASE,
        SummaryLine.PLUGIN_UPDATES,
        SummaryLine.ENVIRONMENTS,
        SummaryLine.UPSTREAM_REVIEWS_ACTION,
        Check(line="answered").summary_label,
        SummaryLine.SETUP,
        SummaryLine.PLAN_STATE_SHA,
    ]


def test_the_setup_check_waits_for_a_step_slower_than_itself(
    session_start_repository: ScratchRepository,
):
    """
    The check answers at once, so it finds what the step writes only by waiting.
    """
    result = run_with_playbook(
        session_start_repository, PlaybookSnippet.SESSION_START_SLOW_UPDATE
    )

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.SETUP) == "ok"


def test_a_session_start_with_the_package_as_installed_runs_the_default_playbook(
    session_start_repository: ScratchRepository, tmp_path: Path
):
    """
    With no module replaced by a stand-in, the runner reads what every distribution
    contributes, runs, and has its row in the summary.
    """
    session_start_repository.replace_package_module(
        module=basstler.github, stand_in=Path(basstler.github.__file__)
    )

    result = run_with_playbook(
        session_start_repository,
        PlaybookSnippet.DEFAULT_PLAYBOOK_AND_CHECK,
        # No local site installed for whoever runs the test is found, so none is moved.
        {
            UserDirectoryVariable.CONFIGURATION_HOME.variable: str(
                tmp_path / "configuration"
            )
        },
    )

    assert result.returncode == 0, result.stderr
    assert f"  {SummaryLine.SESSION_START_STEPS}:" not in result.stdout
    playbook = PlaybookFile(project_root=session_start_repository.project_root).read()
    (check,) = playbook.components_of(kind=Check)
    assert SummaryRow(summary_label=check.summary_label, line=check.line).rendered in (
        result.stdout.splitlines()
    )


def test_the_checks_of_github_are_not_checked_where_the_repository_is_unknown(
    session_start_repository: ScratchRepository,
):
    """
    Neither row reads as a pass where nothing says which repository to ask about.
    """
    result = run_with_playbook(session_start_repository, PlaybookSnippet.GITHUB_CHECKS)

    assert result.returncode == 0, result.stderr
    with pytest.raises(GitCommandFailed) as unnamed:
        Repository.from_configured_remote(
            git=GitCommandRunner(
                working_directory=session_start_repository.project_root
            )
        )
    for label in (SummaryLine.ACTIONS_USAGE, SummaryLine.MAIN_TESTS):
        row = SummaryRow.from_failure(summary_label=label, error=unnamed.value)
        assert row.rendered in result.stdout.splitlines()


def test_the_package_s_rows_say_so_where_no_step_reports_them(
    session_start_repository: ScratchRepository,
):
    """
    The package an install that failed left in place may be of a release before the
    steps, which must not go unsaid.
    """
    result = run_with_playbook(session_start_repository, PlaybookSnippet.EMPTY)

    assert result.returncode == 0, result.stderr
    assert f"  {SummaryLine.SESSION_START_STEPS}:" not in result.stdout
    for label in (SummaryLine.RELEASE, SummaryLine.ENVIRONMENTS):
        assert summary_value(result.stdout, label) == summary_message(
            SummaryMessage.SESSION_START_STEP_NOT_CHECKED
        )


def test_a_runner_that_fails_leaves_one_row_saying_so(
    session_start_repository: ScratchRepository,
):
    """
    A playbook the runner cannot read fails it; the summary says so on one row, and
    its other lines are still there.
    """
    result = run_with_playbook(session_start_repository, PlaybookSnippet.UNDECLARED)

    assert result.returncode == 0, result.stderr
    error = PlaybookNotDeclared(
        path=session_start_repository.project_root / ProjectLocation.PLAYBOOK,
        variable=PlaybookFileVariable.PLAYBOOK,
    )
    assert summary_value(result.stdout, SummaryLine.SESSION_START_STEPS) == (
        summary_message(
            SummaryMessage.SESSION_START_STEPS_NOT_RUN,
            str(error).splitlines()[-1],
            f'"${{BASSTLER_PYTHON}}" -m {basstler.playbook.session_start.__name__}',
        )
    )
    assert summary_value(result.stdout, SummaryLine.CITED_NAMES) == summary_message(
        SummaryMessage.CITED_NAMES_NOT_CHECKED, basstler.document_references.__name__
    )
    for label in (SummaryLine.RELEASE, SummaryLine.ENVIRONMENTS):
        assert summary_value(result.stdout, label) == summary_message(
            SummaryMessage.SESSION_START_STEP_NOT_CHECKED
        )
    assert summary_value(result.stdout, SummaryLine.SETUP) == summary_message(
        SummaryMessage.SETUP_NOT_CHECKED, SetupVerdict.retry_command
    )


def test_the_cited_names_are_not_checked_where_no_step_reports_them(
    session_start_repository: ScratchRepository,
):
    """
    The package an install that failed left in place may be of a release before the
    step, which must not read as every name being shipped.
    """
    result = run_with_playbook(session_start_repository, PlaybookSnippet.EMPTY)

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.CITED_NAMES) == summary_message(
        SummaryMessage.CITED_NAMES_NOT_CHECKED, basstler.document_references.__name__
    )


def test_the_cited_names_stand_below_the_notes_in_the_summary(
    session_start_repository: ScratchRepository,
):
    """
    The hook prints the step's row among the ones it writes itself.
    """
    result = publish_and_run(session_start_repository)

    assert result.returncode == 0, result.stderr
    labels = [line.strip().partition(":")[0] for line in result.stdout.splitlines()]
    assert labels[1:4] == [
        SummaryLine.PERSONAL_NOTES,
        CitedNamesCheck.summary_label,
        SummaryLine.LOCAL_SETTINGS,
    ]


# %% one environment per project


def other_project(repository: ScratchRepository) -> Path:
    """
    :param repository: The fixture-built scratch repository.
    :return: A second git repository beside its project, sharing its package home.
    """
    project = repository.project_root.parent / "other-project"
    project.mkdir()
    repository.run_git(GitSubcommand.INITIALIZE, GitOption.QUIET, cwd=project)
    return project


def configuration_value_in(
    repository: ScratchRepository, project: Path, variable_name: str, **overrides: str
) -> str:
    """
    :param repository: The fixture-built scratch repository, whose plugin is sourced.
    :param project: The project the session names as its own.
    :param variable_name: A variable the shell configuration assigns.
    :param overrides: Further variables the run sets.
    :return: Its value once the configuration is sourced for *project*.
    """
    return repository.configuration_output(
        command=f'printf "%s" "${{{variable_name}}}"',
        **{ScrubbedEnvironmentPrefix.PROJECT_DIRECTORY: str(project), **overrides},
    )


def environment_of(repository: ScratchRepository, project: Path) -> Path:
    """
    Stand in for the environment a session start in *project* created, recording the
    project it belongs to.

    :param repository: The fixture-built scratch repository.
    :param project: The project the environment belongs to.
    :return: The environment's directory.
    """
    directory = Path(
        configuration_value_in(
            repository, project, BasstlerVariable.ENVIRONMENT_DIRECTORY
        )
    )
    directory.mkdir(parents=True)
    repository.configuration_output(
        command=ShellConfigurationFunction.RECORD_BASSTLER_PROJECT,
        **{ScrubbedEnvironmentPrefix.PROJECT_DIRECTORY: str(project)},
    )
    return directory


def test_each_project_has_an_environment_of_its_own(
    session_start_repository: ScratchRepository,
):
    """
    Projects on different plugin releases no longer install over each other's package.
    """
    own = Path(environment_directory(session_start_repository))
    other = Path(
        configuration_value_in(
            session_start_repository,
            other_project(session_start_repository),
            BasstlerVariable.ENVIRONMENT_DIRECTORY,
        )
    )

    assert own != other
    assert own.parent == other.parent


def test_worktrees_of_one_project_share_its_environment(
    session_start_repository: ScratchRepository,
):
    """Worktrees of one project share its environment."""
    worktree = session_start_repository.project_root.parent / "worktree"
    session_start_repository.run_git(
        GitSubcommand.WORKTREE, WorktreeAction.ADD, GitOption.QUIET, str(worktree)
    )

    assert configuration_value_in(
        session_start_repository, worktree, BasstlerVariable.ENVIRONMENT_DIRECTORY
    ) == environment_directory(session_start_repository)


def test_a_session_keeps_its_environment_in_another_repository(
    session_start_repository: ScratchRepository,
):
    """
    A session with several repositories attached runs one plugin, so a command run in
    any of them uses the environment the session start exported.
    """
    session_environment = environment_directory(session_start_repository)

    assert (
        configuration_value_in(
            session_start_repository,
            other_project(session_start_repository),
            BasstlerVariable.ENVIRONMENT_DIRECTORY,
            **{BasstlerVariable.ENVIRONMENT_DIRECTORY: session_environment},
        )
        == session_environment
    )


def test_tells_the_session_which_environment_runs_the_package(
    session_start_repository: ScratchRepository, tmp_path: Path
):
    """Tells the session which environment runs the package."""
    environment_file = tmp_path / "session-environment"

    publish_and_run(
        session_start_repository,
        environment={ScrubbedEnvironmentPrefix.ENVIRONMENT_FILE: str(environment_file)},
    )

    exported = subprocess.run(
        Bash.locate(environment=os.environ).command(
            "-c",
            'source "$0" && printf "%s" "${!1}"',
            environment_file,
            BasstlerVariable.ENVIRONMENT_DIRECTORY,
        ),
        capture_output=True,
        encoding="utf-8",
        check=True,
    ).stdout
    assert exported == environment_directory(session_start_repository)


def test_removes_the_environment_of_a_project_that_is_gone(
    session_start_repository: ScratchRepository,
):
    """Removes the environment of a project that is gone."""
    project = other_project(session_start_repository)
    abandoned = environment_of(session_start_repository, project)
    DirectoryTree(root=project).remove()

    result = run_with_playbook(session_start_repository, PlaybookSnippet.PACKAGE_STEPS)

    assert result.returncode == 0, result.stderr
    assert not abandoned.exists()
    assert summary_value(result.stdout, SummaryLine.ENVIRONMENTS) == (
        AbandonedEnvironmentRemoval.row_of(removed=(abandoned,)).line
    )


def test_keeps_the_environment_of_a_project_that_still_exists(
    session_start_repository: ScratchRepository,
):
    """Keeps the environment of a project that still exists."""
    kept = environment_of(
        session_start_repository, other_project(session_start_repository)
    )

    result = run_with_playbook(session_start_repository, PlaybookSnippet.PACKAGE_STEPS)

    assert result.returncode == 0, result.stderr
    assert kept.is_dir()
    assert Path(environment_directory(session_start_repository)).is_dir()
    assert summary_value(result.stdout, SummaryLine.ENVIRONMENTS) == (
        AbandonedEnvironmentRemoval.row_of(removed=()).line
    )


def test_keeps_the_environment_a_live_install_holds(
    session_start_repository: ScratchRepository, running_shell_process_id: int
):
    """Keeps the environment a live install holds."""
    project = other_project(session_start_repository)
    installing = environment_of(session_start_repository, project)
    marker = Path(
        configuration_value_in(
            session_start_repository, project, ConfigurationVariable.INSTALL_MARKER
        )
    )
    marker.parent.mkdir(parents=True)
    TextFile(path=marker).write(text=f"{running_shell_process_id}\n")
    DirectoryTree(root=project).remove()

    result = run_with_playbook(session_start_repository, PlaybookSnippet.PACKAGE_STEPS)

    assert result.returncode == 0, result.stderr
    assert installing.is_dir()


def test_never_removes_the_environment_the_session_runs(
    session_start_repository: ScratchRepository,
):
    """
    A session exported an environment whose project has since gone; it still runs it.
    """
    project = other_project(session_start_repository)
    running = environment_of(session_start_repository, project)
    exported = configuration_value_in(
        session_start_repository, project, BasstlerVariable.ENVIRONMENT_DIRECTORY
    )
    DirectoryTree(root=project).remove()

    result = run_with_playbook(
        session_start_repository,
        PlaybookSnippet.PACKAGE_STEPS,
        environment={BasstlerVariable.ENVIRONMENT_DIRECTORY: exported},
    )

    assert result.returncode == 0, result.stderr
    assert running.is_dir()


# %% every message renders


def test_every_summary_message_renders_something():
    """
    Every message this module names resolves to a shell function that prints something,
    given three placeholder arguments.
    """
    for message in SummaryMessage:
        assert summary_message(message, "first", "second", "third").strip() != ""


def test_reports_a_tracking_issue_written_in_quotes(
    session_start_repository: ScratchRepository,
):
    """A quoted number names the same tracking issue as a bare one."""
    result = publish_and_run(
        session_start_repository,
        {
            PersonalNotesPath.BRANCH_INDEX: branch_index(
                {ScratchBranch.WORK: PLAN_IDENTIFIER}
            ),
            MANIFEST_PATH: TextFile(
                path=DatasetLocation.DIRECTORY / "plan-with-quoted-tracking-issue.yaml"
            ).read(),
        },
    )

    assert result.returncode == 0, result.stderr
    assert summary_value(result.stdout, SummaryLine.PLAN) == summary_message(
        SummaryMessage.BRANCH_TRACKED_IN_PLAN, PLAN_IDENTIFIER, TRACKING_ISSUE
    )
