"""
Integration tests for check-setup.sh's per-check reporting and exit code.

Run against a scratch project root with a local bare repository standing in for the
personal-notes remote - no network access or real personal-notes branch involved.
"""

from __future__ import annotations

import os
import random
import shutil
import subprocess
import sys
from dataclasses import dataclass
from enum import StrEnum
from importlib.metadata import version
from pathlib import Path

import pytest

from basstler.environment import (
    EnvironmentFlag,
    PythonVariable,
    UserDirectoryVariable,
)
from basstler.exit_codes import INTERRUPTED_EXIT_STATUS, SetupCheckExitCode
from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.configuration import GitConfigurationKey
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import (
    GitSubcommand,
    RemoteAction,
    RemoteSubcommand,
)
from basstler.locations import (
    BasstlerVariable,
    ClaudeCodeStateLocation,
    ClaudeCodeVariable,
    PackageLocation,
    PluginLocation,
    ProjectLocation,
)
from basstler.setup import checks, dependencies
from basstler.setup.feature_tips import FeatureTipsSetup
from basstler.setup.inspection import setup_app
from basstler.setup.locations import SetupPluginLocation, SetupUserDataLocation
from basstler.plan_site.locations import SiteWorkflowLocation, SiteProjectLocation
from basstler.plan_site import publication
from basstler.plan_site.hub import HubFileKey
from basstler.playbook import session_start
from basstler.playbook.session_start import NOT_CHECKED_PREFIX, SummaryRow
from basstler.plugin_root import PluginRoot
from basstler.shell_configuration import FetchedBranchReference, PersonalNotesSetting
from basstler.text_file import TextFile
from basstler.setup.gate import BasstlerSkill, UpstreamReviews
from basstler.setup.report import (
    CheckStatus,
    InspectedClone,
    SetupCheckName,
    SetupCheckScript,
    SetupReport,
)
import basstler_testing
from basstler_testing.constants.environment import (
    ConfigurationVariable,
    InterpreterVariable,
    ScrubbedEnvironmentPrefix,
    TemporaryDirectoryVariable,
)
from basstler_testing.constants.notes import RepositoryAddressSample, ScratchBranch
from basstler_testing.constants.paths import DatasetLocation, PlaybookSnippet
from basstler_testing.constants.stack import RemoteName
from basstler_testing.interruption import InterruptedCommand
from basstler_testing.project_declaration import ProjectDeclaration
from basstler_testing.scratch_repository import (
    SCRATCH_IDENTITY,
    ScratchRepository,
    SetupPrerequisiteFile,
    initialize_bare_repository,
)
from basstler_testing.script_runner import BashScriptRunner
from basstler_testing.setup_checks import AnnouncedHangingCheck, HangingCheck
from basstler_testing.slow_remote import SlowTransport, SlowUploadPack

from ..bash_path import BashPath

# %% the scratch layout


@pytest.fixture
def check_setup_repository(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    A scratch repository on which every check-setup.sh check passes, for a test to break
    exactly one of them.

    :param scratch_repository: The initialized scratch repository and notes remote.
    :return: The same repository, fully set up.
    """
    scratch_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        SetupPluginLocation.SETUP_CHECK_SCRIPT.name,
    )
    scratch_repository.install_package()

    scratch_repository.write_setup_prerequisites()
    scratch_repository.write(relative_path="CLAUDE.local.md", content="notes\n")

    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.publish_notes_branch(
        files={
            ProjectLocation.PERSONAL_NOTES_DOCUMENT: "my notes\n",
            ProjectLocation.GIT_IDENTITY: SCRATCH_IDENTITY.to_git_config_file(),
        }
    )
    scratch_repository.resolve_notes_remote_to()
    return scratch_repository


def run_check_setup(
    repository: ScratchRepository,
    *arguments: str,
    requested_checks: frozenset[SetupCheckName] = frozenset(SetupCheckName),
    **environment_overrides: str,
) -> SetupReport:
    """
    Run the scratch layout's check-setup.sh and parse its report.

    :param repository: A fixture-built scratch repository.
    :param arguments: The flags to pass besides :attr:`OnlyFlag.ONLY`.
    :param requested_checks: The checks to report on, each passed after
        :attr:`OnlyFlag.ONLY` unless every check is requested.
    :param environment_overrides: Environment variables to set for this run, for the
        tests that exercise resolution from the environment.
    :return: The parsed report.
    """
    only_arguments = (
        []
        if requested_checks == frozenset(SetupCheckName)
        else [
            argument
            for check in sorted(requested_checks)
            for argument in (OnlyFlag.ONLY, check)
        ]
    )
    return SetupReport.from_completed_process(
        process=repository.run_hook_script(
            *arguments,
            *only_arguments,
            **environment_overrides,
            script_name=SetupPluginLocation.SETUP_CHECK_SCRIPT.name,
        ),
        requested_checks=requested_checks,
    )


class OnlyFlag(StrEnum):
    """
    The check-setup.sh flags these tests pass.
    """

    ONLY = "--only"
    """
    Reports only the check named after it.
    """

    REQUIRE_UPSTREAM = "--require-upstream"
    """
    Makes a project naming no upstream a check that needs setup.
    """


# %% the already-set-up fast path


def test_reports_no_work_needed_when_everything_is_in_place(
    check_setup_repository: ScratchRepository,
):
    """Reports no work needed when everything is in place."""
    report = run_check_setup(check_setup_repository)
    assert report.exit_code is SetupCheckExitCode.SUCCESS
    needing_setup = [
        check
        for check, result in report.results.items()
        if result.status == CheckStatus.NEEDS_SETUP
    ]
    assert needing_setup == []


def test_reports_every_check_it_documents(check_setup_repository: ScratchRepository):
    """Reports every check it documents."""
    report = run_check_setup(check_setup_repository)
    assert set(report.results) == set(SetupCheckName)


def test_reports_every_check_it_documents_when_the_notes_branch_is_missing(
    check_setup_repository: ScratchRepository, tmp_path: Path
):
    """Reports every check it documents when the notes branch is missing."""
    check_setup_repository.resolve_notes_remote_to(
        remote=initialize_bare_repository(tmp_path / "empty-remote.git")
    )

    report = run_check_setup(check_setup_repository)

    assert set(report.results) == set(SetupCheckName)


# %% the personal-notes branch


def test_reports_a_missing_notes_branch_and_the_remotes_it_tried(
    check_setup_repository: ScratchRepository, tmp_path: Path
):
    """Reports a missing notes branch and the remotes it tried."""
    empty_remote = initialize_bare_repository(tmp_path / "empty-remote.git")
    check_setup_repository.resolve_notes_remote_to(remote=empty_remote)

    report = run_check_setup(check_setup_repository)
    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
    assert report.results[SetupCheckName.NOTES_BRANCH].status == CheckStatus.NEEDS_SETUP
    assert str(empty_remote) in report.results[SetupCheckName.NOTES_BRANCH].detail


def test_does_not_check_for_the_notes_file_when_its_branch_is_missing(
    check_setup_repository: ScratchRepository, tmp_path: Path
):
    """Does not check for the notes file when its branch is missing."""
    check_setup_repository.resolve_notes_remote_to(
        remote=initialize_bare_repository(tmp_path / "empty-remote.git")
    )

    report = run_check_setup(check_setup_repository)
    assert report.results[SetupCheckName.NOTES_FILE].status == CheckStatus.NEEDS_SETUP
    assert report.results[SetupCheckName.NOTES_FILE].detail == (
        "not checked - the branch that would hold it doesn't exist yet"
    )


def test_reports_a_notes_branch_that_exists_but_holds_no_notes_file(
    check_setup_repository: ScratchRepository,
):
    """Reports a notes branch that exists but holds no notes file."""
    other_notes = (ProjectLocation.PERSONAL_NOTES / "some-other-notes.md").as_posix()
    check_setup_repository.run_git(
        GitSubcommand.CONFIGURATION, "claude.personalNotesPath", other_notes
    )

    report = run_check_setup(check_setup_repository)
    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
    assert report.results[SetupCheckName.NOTES_BRANCH].status == CheckStatus.OK
    assert report.results[SetupCheckName.NOTES_FILE].status == CheckStatus.NEEDS_SETUP
    assert other_notes in report.results[SetupCheckName.NOTES_FILE].detail


# %% the plan site


def test_a_notes_branch_without_the_dispatch_workflow_says_how_to_publish(
    check_setup_repository: ScratchRepository,
):
    """A notes branch without the dispatch workflow says how to publish."""
    report = run_check_setup(check_setup_repository)
    assert report.exit_code is SetupCheckExitCode.SUCCESS
    assert report.results[SetupCheckName.PLAN_SITE].status == CheckStatus.INFORMATIONAL
    assert publication.__name__ in report.results[SetupCheckName.PLAN_SITE].detail


def test_a_listed_repository_without_the_dispatch_workflow_names_the_site_it_is_missing_from(
    check_setup_repository: ScratchRepository,
):
    """
    A listed repository without the dispatch workflow names the site it is missing from.
    """
    site_url = "https://an-owner.github.io/plans/"
    check_setup_repository.update_notes_branch_file(
        relative_path=SiteProjectLocation.PLAN_HUB,
        content=f"registry: an-owner/notes\n{HubFileKey.SITE_URL}: {site_url}\n",
    )

    report = run_check_setup(check_setup_repository)

    plan_site = report.results[SetupCheckName.PLAN_SITE]
    assert plan_site.status == CheckStatus.INFORMATIONAL
    assert site_url in plan_site.detail
    assert publication.__name__ in plan_site.detail


def test_a_dispatch_workflow_whose_runs_cannot_be_read_is_not_checked(
    plan_site_not_checked: ScratchRepository,
):
    """
    Its row says so, and the run fails.
    """
    report = run_check_setup(plan_site_not_checked)

    plan_site = report.results[SetupCheckName.PLAN_SITE]
    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
    assert plan_site.status == CheckStatus.UNVERIFIED
    assert plan_site.detail.startswith(NOT_CHECKED_PREFIX)


# %% the plan site access


def test_a_clone_no_plan_site_lists_reports_the_access_check_as_context(
    check_setup_repository: ScratchRepository,
):
    """A clone no plan site lists reports the access check as context."""
    report = run_check_setup(
        check_setup_repository, **{ClaudeCodeVariable.REMOTE: EnvironmentFlag.TRUE}
    )

    assert (
        report.results[SetupCheckName.PLAN_SITE_ACCESS].status
        == CheckStatus.INFORMATIONAL
    )


@pytest.mark.parametrize(
    "site_url", ["null", "https://plans.example.org/"], ids=["none", "not-on-pages"]
)
def test_a_hub_naming_no_site_repository_reports_the_access_check_as_context(
    check_setup_repository: ScratchRepository, site_url: str
):
    """
    No access was checked, since no repository builds the site.
    """
    check_setup_repository.update_notes_branch_file(
        relative_path=SiteProjectLocation.PLAN_HUB,
        content=f"registry: an-owner/notes\n{HubFileKey.SITE_URL}: {site_url}\n",
    )

    report = run_check_setup(check_setup_repository)

    access = report.results[SetupCheckName.PLAN_SITE_ACCESS]
    assert access.status == CheckStatus.INFORMATIONAL


def test_notes_on_the_branch_s_upstream_only_report_the_access_check_as_context(
    check_setup_repository: ScratchRepository, tmp_path: Path
):
    """
    A plan save saves those notes, but looks for the site on the configured remote.
    """
    repository = check_setup_repository
    repository.update_notes_branch_file(
        relative_path=SiteProjectLocation.PLAN_HUB,
        content=f"registry: an-owner/notes\n{HubFileKey.SITE_URL}: https://an-owner.github.io/plans/\n",
    )
    repository.run_git(
        GitSubcommand.REMOTE,
        RemoteAction.ADD,
        RemoteName.UPSTREAM,
        str(repository.notes_remote_path),
    )
    repository.run_git(RemoteSubcommand.FETCH, GitOption.QUIET, RemoteName.UPSTREAM)
    repository.run_git(
        GitSubcommand.BRANCH,
        f"--set-upstream-to=upstream/{ScratchBranch.PERSONAL_NOTES}",
    )
    repository.resolve_notes_remote_to(
        remote=initialize_bare_repository(tmp_path / "without-notes.git")
    )

    report = run_check_setup(repository)

    assert report.results[SetupCheckName.NOTES_BRANCH].status == CheckStatus.OK
    access = report.results[SetupCheckName.PLAN_SITE_ACCESS]
    assert access.status == CheckStatus.INFORMATIONAL


@pytest.fixture
def plan_site_not_checked(
    check_setup_repository: ScratchRepository,
) -> ScratchRepository:
    """
    The scratch repository with a dispatch workflow on notes kept off GitHub, whose runs
    nothing can read, so its plan site check alone fails.
    """
    check_setup_repository.update_notes_branch_file(
        relative_path=SiteWorkflowLocation.PLAN_SITE_DISPATCH,
        content="name: Plan site dispatch\n",
    )
    return check_setup_repository


# %% the package's version


def test_the_latest_release_is_reported_beside_the_installed_package(
    check_setup_repository: ScratchRepository,
):
    """The latest release is reported beside the installed package."""
    latest_release = "v0.10.0"
    check_setup_repository.run_git(GitSubcommand.TAG, latest_release)

    report = run_check_setup(check_setup_repository)

    version = report.results[SetupCheckName.BASSTLER_VERSION]
    assert version.status == CheckStatus.INFORMATIONAL
    assert latest_release in version.detail


def test_a_latest_release_that_cannot_be_read_says_where_it_was_looked_for(
    check_setup_repository: ScratchRepository,
):
    """A latest release that cannot be read says where it was looked for."""
    report = run_check_setup(check_setup_repository)

    version = report.results[SetupCheckName.BASSTLER_VERSION]
    assert version.status == CheckStatus.INFORMATIONAL
    assert str(check_setup_repository.project_root) in version.detail


def test_a_package_of_another_release_than_the_plugin_s_is_mismatched(
    check_setup_repository: ScratchRepository,
):
    """
    Hooks of one release calling the package of another can pass options it no longer
    accepts, so the pair being two releases is a status of its own, failing the run.
    """
    check_setup_repository.detach_plugin_from_checkout()
    check_setup_repository.release_plugin_as(version="0.0.1")

    report = run_check_setup(check_setup_repository)

    assert (
        report.results[SetupCheckName.BASSTLER_VERSION].status == CheckStatus.MISMATCHED
    )
    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE


def test_a_plugin_naming_no_release_outside_a_checkout_is_mismatched(
    check_setup_repository: ScratchRepository,
):
    """
    Nothing pins the package to a plugin that names no release, so the pair cannot be
    told apart from two releases.
    """
    check_setup_repository.detach_plugin_from_checkout()

    report = run_check_setup(check_setup_repository)

    assert (
        report.results[SetupCheckName.BASSTLER_VERSION].status == CheckStatus.MISMATCHED
    )


def test_a_package_of_the_plugin_s_release_passes(
    check_setup_repository: ScratchRepository,
):
    """
    The package installed at the plugin's own release is what every hook expects.
    """
    check_setup_repository.detach_plugin_from_checkout()
    check_setup_repository.release_plugin_as(
        version=version(PackageLocation.DIRECTORY.value.name)
    )

    report = run_check_setup(
        check_setup_repository,
        requested_checks=frozenset({SetupCheckName.BASSTLER_VERSION}),
    )

    assert report.results[SetupCheckName.BASSTLER_VERSION].status == CheckStatus.OK
    assert report.exit_code is SetupCheckExitCode.SUCCESS


# %% whether the plugin updates itself


def test_a_plugin_run_from_a_checkout_is_said_to_update_from_nowhere(
    check_setup_repository: ScratchRepository,
):
    """
    A plugin no marketplace installed is context, never a setup step: no setting of
    Claude Code's updates it.
    """
    report = run_check_setup(
        check_setup_repository,
        requested_checks=frozenset({SetupCheckName.PLUGIN_UPDATES}),
    )

    result = report.results[SetupCheckName.PLUGIN_UPDATES]
    assert result.status == CheckStatus.INFORMATIONAL
    assert f"runs from {check_setup_repository.plugin_root}," in result.detail


# %% whether Claude Code shows new features' hints


def test_reports_whether_claude_code_shows_the_feature_tips(
    check_setup_repository: ScratchRepository, tmp_path: Path
):
    """
    The row is the module's own answer for the settings and data directories the
    script runs with.
    """
    settings_directory = tmp_path / "claude-settings"
    data_directory = tmp_path / "data"
    report = run_check_setup(
        check_setup_repository,
        requested_checks=frozenset({SetupCheckName.FEATURE_TIPS}),
        **{
            ClaudeCodeVariable.CONFIGURATION_DIRECTORY: str(settings_directory),
            UserDirectoryVariable.DATA_HOME.variable: str(data_directory),
            ClaudeCodeVariable.REMOTE: "",
        },
    )

    expected = FeatureTipsSetup(
        user_settings=settings_directory / ClaudeCodeStateLocation.USER_SETTINGS,
        tips_file=SetupUserDataLocation.FEATURE_TIPS.under_data_directory(
            environment={UserDirectoryVariable.DATA_HOME.variable: str(data_directory)}
        ),
    ).status()
    assert report.results[SetupCheckName.FEATURE_TIPS] == expected


# %% who commits here would be authored as


def test_reports_a_recorded_identity_that_matches_this_clone(
    check_setup_repository: ScratchRepository,
):
    """Reports a recorded identity that matches this clone."""
    report = run_check_setup(check_setup_repository)
    assert report.results[SetupCheckName.GIT_IDENTITY].status == CheckStatus.OK
    assert (
        f"{SCRATCH_IDENTITY.name} <{SCRATCH_IDENTITY.email}>"
        in report.results[SetupCheckName.GIT_IDENTITY].detail
    )


def test_reports_a_notes_branch_that_records_no_identity(
    check_setup_repository: ScratchRepository,
):
    """Reports a notes branch that records no identity."""
    check_setup_repository.remove_from_notes_branch(
        relative_path=ProjectLocation.GIT_IDENTITY
    )

    report = run_check_setup(check_setup_repository)
    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
    assert report.results[SetupCheckName.GIT_IDENTITY].status == CheckStatus.NEEDS_SETUP
    assert (
        f"{SCRATCH_IDENTITY.name} <{SCRATCH_IDENTITY.email}>"
        in report.results[SetupCheckName.GIT_IDENTITY].detail
    )


def test_reports_a_recorded_identity_this_clone_does_not_commit_as(
    check_setup_repository: ScratchRepository,
):
    """Reports a recorded identity this clone does not commit as."""
    check_setup_repository.run_git(
        GitSubcommand.CONFIGURATION, GitConfigurationKey.USER_NAME, "Somebody Else"
    )

    report = run_check_setup(check_setup_repository)
    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
    assert report.results[SetupCheckName.GIT_IDENTITY].status == CheckStatus.NEEDS_SETUP
    detail = report.results[SetupCheckName.GIT_IDENTITY].detail
    assert f"{SCRATCH_IDENTITY.name} <{SCRATCH_IDENTITY.email}>" in detail
    assert f"Somebody Else <{SCRATCH_IDENTITY.email}>" in detail


def test_reads_the_identity_the_environment_overrides_config_with(
    check_setup_repository: ScratchRepository,
):
    """Reads the identity the environment overrides config with."""
    report = run_check_setup(
        check_setup_repository,
        GIT_AUTHOR_NAME="Environment Author",
        GIT_AUTHOR_EMAIL="environment@example.com",
    )
    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
    assert report.results[SetupCheckName.GIT_IDENTITY].status == CheckStatus.NEEDS_SETUP
    assert (
        "Environment Author <environment@example.com>"
        in report.results[SetupCheckName.GIT_IDENTITY].detail
    )


def test_does_not_check_the_identity_when_the_notes_branch_is_missing(
    check_setup_repository: ScratchRepository, tmp_path: Path
):
    """Does not check the identity when the notes branch is missing."""
    check_setup_repository.resolve_notes_remote_to(
        remote=initialize_bare_repository(tmp_path / "empty-remote.git")
    )

    report = run_check_setup(check_setup_repository)
    assert report.results[SetupCheckName.GIT_IDENTITY].status == CheckStatus.NEEDS_SETUP
    assert report.results[SetupCheckName.GIT_IDENTITY].detail == (
        "not checked - the branch that would record it doesn't exist yet"
    )


# %% how each setting was resolved


def test_reports_which_source_each_resolved_setting_came_from(
    check_setup_repository: ScratchRepository,
):
    """Reports which source each resolved setting came from."""
    report = run_check_setup(check_setup_repository)
    assert (
        "from git config claude.personalNotesRemote"
        in report.results[SetupCheckName.NOTES_REMOTE].detail
    )
    assert report.results[SetupCheckName.NOTES_BRANCH_NAME].detail == (
        f"{ScratchBranch.PERSONAL_NOTES} (from built-in default)"
    )
    assert report.results[SetupCheckName.NOTES_PATH].detail == (
        f"{ProjectLocation.PERSONAL_NOTES_DOCUMENT.as_posix()} (from built-in default)"
    )


@pytest.mark.parametrize("named", [True, False], ids=["by name", "by URL"])
def test_the_notes_remote_is_reported_without_its_credential(
    check_setup_repository: ScratchRepository, named: bool
):
    """
    The report says which address the notes go to, never the token in the remote's URL.
    """
    token = "a-token-of-no-known-shape"
    address = "127.0.0.1:1/owner/notes"
    url = f"http://user:{token}@{address}"
    check_setup_repository.run_git(GitSubcommand.REMOTE, RemoteAction.ADD, "notes", url)
    check_setup_repository.run_git(
        GitSubcommand.CONFIGURATION,
        PersonalNotesSetting.REMOTE.git_config_key,
        "notes" if named else url,
    )

    report = run_check_setup(check_setup_repository)

    assert report.results[SetupCheckName.NOTES_REMOTE_URL].detail.endswith(address)
    assert not [
        check for check, result in report.results.items() if token in result.detail
    ]


def test_reports_a_notes_remote_resolved_from_origin_s_pointer(
    check_setup_repository: ScratchRepository,
):
    """
    A clone whose session start followed origin's pointer reads its notes from the
    repository the pointer named, and says so.
    """
    repository = check_setup_repository
    repository.run_git(
        GitSubcommand.CONFIGURATION,
        GitOption.UNSET,
        PersonalNotesSetting.REMOTE.git_config_key,
    )
    record = Path(
        repository.configuration_value(
            variable_name=ConfigurationVariable.NOTES_REPOSITORY_RECORD
        )
    )
    record.parent.mkdir(parents=True, exist_ok=True)
    repository.serve_url_from_notes_remote(clone_url=RepositoryAddressSample.URL)
    TextFile(path=record).write(text=f"{RepositoryAddressSample.URL}\n")
    source = repository.configuration_value(
        variable_name=ConfigurationVariable.NOTES_REMOTE_SOURCE
    )

    report = run_check_setup(repository)

    assert report.results[SetupCheckName.NOTES_REMOTE].detail == (
        f"{RepositoryAddressSample.URL} (from {source})"
    )
    assert report.results[SetupCheckName.NOTES_BRANCH].status == CheckStatus.OK


def test_reports_a_setting_resolved_from_the_environment(
    check_setup_repository: ScratchRepository,
):
    """Reports a setting resolved from the environment."""
    notes_path = (ProjectLocation.PERSONAL_NOTES / "from-the-environment.md").as_posix()
    report = run_check_setup(
        check_setup_repository, CLAUDE_PERSONAL_NOTES_PATH=notes_path
    )
    assert report.results[SetupCheckName.NOTES_PATH].detail == (
        f"{notes_path} (from environment variable CLAUDE_PERSONAL_NOTES_PATH)"
    )


# %% the plugin's own files


def test_reports_which_tooling_files_the_plugin_is_missing(
    check_setup_repository: ScratchRepository,
):
    """Reports which tooling files the plugin is missing."""
    (check_setup_repository.plugin_root / SetupPrerequisiteFile.PLAN_SCHEMA).unlink()

    report = run_check_setup(check_setup_repository)
    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
    assert (
        report.results[SetupCheckName.TOOLING_FILES].status == CheckStatus.NEEDS_SETUP
    )
    missing_file = (
        check_setup_repository.plugin_root / SetupPrerequisiteFile.PLAN_SCHEMA
    )
    assert (
        missing_file.as_posix() in report.results[SetupCheckName.TOOLING_FILES].detail
    )
    assert (
        SetupPrerequisiteFile.PLUGIN_MANIFEST
        not in report.results[SetupCheckName.TOOLING_FILES].detail
    )


def test_reports_a_session_start_hook_that_is_not_registered(
    check_setup_repository: ScratchRepository,
):
    """Reports a session start hook that is not registered."""
    (
        check_setup_repository.plugin_root
        / PluginLocation.HOOKS.value.name
        / "hooks.json"
    ).write_text("{}\n", encoding="utf-8")

    report = run_check_setup(check_setup_repository)
    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
    assert (
        report.results[SetupCheckName.SESSION_START_HOOK].status
        == CheckStatus.NEEDS_SETUP
    )


def test_reports_a_claude_local_md_that_is_not_gitignored(
    check_setup_repository: ScratchRepository,
):
    """Reports a claude local md that is not gitignored."""
    check_setup_repository.write(relative_path=".gitignore", content="something-else\n")

    report = run_check_setup(check_setup_repository)
    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
    assert (
        report.results[SetupCheckName.CLAUDE_LOCAL_MD_IGNORED].status
        == CheckStatus.NEEDS_SETUP
    )


# %% package dependencies


def test_reports_declared_dependencies_that_are_not_installed(
    check_setup_repository: ScratchRepository,
):
    """
    A requirement the checkout declares and nothing installed fails the check, naming it.
    """
    check_setup_repository.package_declaration.write_text(
        DatasetLocation.PARTLY_INSTALLED_PROJECT.read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    installed, uninstalled = ProjectDeclaration.read(
        path=DatasetLocation.PARTLY_INSTALLED_PROJECT
    ).dependencies

    report = run_check_setup(check_setup_repository)
    detail = report.results[SetupCheckName.PACKAGE_DEPENDENCIES].detail
    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
    assert (
        report.results[SetupCheckName.PACKAGE_DEPENDENCIES].status
        == CheckStatus.NEEDS_SETUP
    )
    assert uninstalled in detail
    assert installed not in detail


def test_missing_dependencies_in_windows_lines_are_one_row(
    check_setup_repository: ScratchRepository,
):
    """
    Python on Windows ends each requirement it prints with a carriage return, which must
    not split the missing ones into rows the report cannot read.
    """
    check_setup_repository.replace_package_module(
        module=dependencies,
        stand_in=DatasetLocation.DEPENDENCIES_MISSING_WINDOWS_LINES_STUB,
    )

    report = run_check_setup(check_setup_repository)

    assert (
        report.results[SetupCheckName.PACKAGE_DEPENDENCIES].status
        == CheckStatus.NEEDS_SETUP
    )


def test_reports_a_declaration_it_cannot_read_rather_than_nothing_missing(
    check_setup_repository: ScratchRepository,
):
    """
    A declaration the lookup cannot parse says nothing about what is installed, so it is
    not reported as an environment with nothing missing.
    """
    check_setup_repository.package_declaration.write_text(
        "this is not toml\n", encoding="utf-8"
    )

    report = run_check_setup(check_setup_repository)

    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
    assert (
        report.results[SetupCheckName.PACKAGE_DEPENDENCIES].status
        == CheckStatus.UNVERIFIED
    )


def mark_an_install_in_progress(repository: ScratchRepository, process_id: int) -> None:
    """
    Leave the marker a session start writes while it installs the package.

    :param repository: A fixture-built scratch repository.
    :param process_id: The process the marker names as the installer.
    """
    marker = Path(
        repository.configuration_value(
            variable_name=ConfigurationVariable.INSTALL_MARKER
        )
    )
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(f"{process_id}\n", encoding="utf-8")


def test_reports_dependencies_a_session_start_is_installing_as_in_progress(
    check_setup_repository: ScratchRepository, running_shell_process_id: int
):
    """Reports dependencies a session start is installing as in progress."""
    mark_an_install_in_progress(check_setup_repository, running_shell_process_id)

    report = run_check_setup(check_setup_repository)

    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
    assert (
        report.results[SetupCheckName.PACKAGE_DEPENDENCIES].status
        == CheckStatus.IN_PROGRESS
    )


def test_a_marker_left_by_an_install_that_ended_is_not_in_progress(
    check_setup_repository: ScratchRepository,
):
    """A marker left by an install that ended is not in progress."""
    finished = subprocess.Popen(["true"])
    finished.wait()
    mark_an_install_in_progress(check_setup_repository, finished.pid)

    report = run_check_setup(check_setup_repository)

    assert report.results[SetupCheckName.PACKAGE_DEPENDENCIES].status == CheckStatus.OK


def test_waiting_for_an_install_still_running_gives_up_after_its_timeout(
    check_setup_repository: ScratchRepository, running_shell_process_id: int
):
    """Waiting for an install still running gives up after its timeout."""
    mark_an_install_in_progress(check_setup_repository, running_shell_process_id)

    status = check_setup_repository.configuration_output(
        command="wait_for_basstler_install 0; printf '%s' \"$?\""
    )

    assert status == "1"


def test_waiting_for_an_install_that_ended_returns_at_once(
    check_setup_repository: ScratchRepository,
):
    """Waiting for an install that ended returns at once."""
    finished = subprocess.Popen(["true"])
    finished.wait()
    mark_an_install_in_progress(check_setup_repository, finished.pid)

    status = check_setup_repository.configuration_output(
        command="wait_for_basstler_install 0; printf '%s' \"$?\""
    )

    assert status == "0"


# %% the outcome of it all working


def test_reports_a_claude_local_md_that_was_never_written(
    check_setup_repository: ScratchRepository,
):
    """Reports a claude local md that was never written."""
    (check_setup_repository.project_root / "CLAUDE.local.md").unlink()

    report = run_check_setup(check_setup_repository)
    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
    assert (
        report.results[SetupCheckName.CLAUDE_LOCAL_MD].status == CheckStatus.NEEDS_SETUP
    )


# %% where it runs


@pytest.fixture
def outside_any_repository(tmp_path: Path) -> Path:
    """
    :return: A directory no git work tree contains.
    """
    outside = tmp_path / "outside-any-repository"
    outside.mkdir()
    return outside


def run_check_setup_outside(
    check_setup_repository: ScratchRepository, outside: Path
) -> subprocess.CompletedProcess[str]:
    """
    :param check_setup_repository: The repository whose plugin and home are used.
    :param outside: The directory to run in.
    :return: The finished check-setup.sh run.
    """
    runner = BashScriptRunner(
        project_root=outside,
        removed_variable_prefixes=tuple(ScrubbedEnvironmentPrefix),
        script_path=check_setup_repository.plugin_root
        / PluginLocation.HOOKS.value.name
        / SetupPluginLocation.SETUP_CHECK_SCRIPT.name,
    )
    return runner.run(
        **{ConfigurationVariable.HOME: str(check_setup_repository.basstler_home)}
    )


def test_run_outside_a_repository_reports_nothing_and_exits_distinctly(
    check_setup_repository: ScratchRepository, outside_any_repository: Path
):
    """
    Outside a work tree no row is printed, and the status says why.
    """
    result = run_check_setup_outside(check_setup_repository, outside_any_repository)

    assert result.returncode == SetupCheckExitCode.NOT_IN_REPOSITORY
    assert result.stdout == ""


def test_run_outside_a_repository_names_the_directory_on_stderr(
    check_setup_repository: ScratchRepository, outside_any_repository: Path
):
    """
    The refusal names the directory it was run in, so the reader can tell what to fix.
    """
    result = run_check_setup_outside(check_setup_repository, outside_any_repository)

    assert BashPath(path=outside_any_repository.resolve()).text in result.stderr


# %% reporting only the requested checks


def test_only_the_requested_checks_are_reported(
    check_setup_repository: ScratchRepository,
):
    """Only the requested checks are reported."""
    report = run_check_setup(
        check_setup_repository,
        requested_checks=frozenset(
            {SetupCheckName.NOTES_BRANCH, SetupCheckName.NOTES_FILE}
        ),
    )

    assert set(report.results) == {
        SetupCheckName.NOTES_BRANCH,
        SetupCheckName.NOTES_FILE,
    }


def test_a_failing_unrequested_check_does_not_fail_the_requested_one(
    plan_site_not_checked: ScratchRepository,
):
    """A failing unrequested check does not fail the requested one."""
    plan_site_not_checked.write(
        relative_path=ProjectLocation.PROJECT_STACK_CONFIGURATION,
        content=DatasetLocation.SCRATCH_FORK_STACK_CONFIGURATION.read_text(
            encoding="utf-8"
        ),
    )

    report = run_check_setup(
        plan_site_not_checked,
        OnlyFlag.REQUIRE_UPSTREAM,
        requested_checks=frozenset({SetupCheckName.STACK_UPSTREAM}),
    )

    assert report.exit_code is SetupCheckExitCode.SUCCESS
    assert report.results[SetupCheckName.STACK_UPSTREAM].status == CheckStatus.OK


@pytest.mark.parametrize("check", list(SetupCheckName))
def test_every_documented_check_can_be_requested(
    check_setup_repository: ScratchRepository, check: SetupCheckName
):
    """Every documented check can be requested."""
    report = run_check_setup(
        check_setup_repository, requested_checks=frozenset({check})
    )

    assert set(report.results) == {check}


def test_an_unknown_check_is_a_usage_error(check_setup_repository: ScratchRepository):
    """An unknown check is a usage error."""
    result = check_setup_repository.run_hook_script(
        OnlyFlag.ONLY,
        "no_such_check",
        script_name=SetupPluginLocation.SETUP_CHECK_SCRIPT.name,
    )

    assert result.returncode == SetupCheckExitCode.USAGE
    assert result.stdout == ""


# %% each skill's setup gate


def gate_script(repository: ScratchRepository) -> SetupCheckScript:
    """
    :param repository: A fixture-built scratch repository.
    :return: Its check-setup.sh, run as :meth:`ScratchRepository.run_hook_script` runs it.
    """
    return SetupCheckScript(
        clone=InspectedClone(
            project_root=repository.project_root,
            plugin_root=PluginRoot(directory=repository.plugin_root),
        ),
        environment=repository.runner_environment(
            **{ConfigurationVariable.REPOSITORY_URL: str(repository.project_root)}
        ),
    )


PLANNING_SKILLS = [
    skill
    for skill in BasstlerSkill.every_skill()
    if SetupCheckName.STACK_UPSTREAM not in skill.required_checks
]
"""
The gated skills that need no upstream named.
"""


@pytest.mark.parametrize("skill", BasstlerSkill.every_skill())
def test_a_gate_reports_exactly_the_checks_its_skill_needs(
    check_setup_repository: ScratchRepository, skill: type[BasstlerSkill]
):
    """
    A gate prints a row for each check its skill needs, and for no other.
    """
    check_setup_repository.write(
        relative_path=ProjectLocation.PROJECT_STACK_CONFIGURATION,
        content=DatasetLocation.SCRATCH_FORK_STACK_CONFIGURATION.read_text(
            encoding="utf-8"
        ),
    )

    report = skill.gate(script=gate_script(check_setup_repository))

    assert set(report.results) == skill.required_checks


@pytest.mark.parametrize("skill", PLANNING_SKILLS)
def test_a_plan_site_that_is_not_checked_does_not_stop_a_planning_skill(
    plan_site_not_checked: ScratchRepository, skill: type[BasstlerSkill]
):
    """
    The row that sent every skill into the setup no longer gates a planning skill.
    """
    report = skill.gate(script=gate_script(plan_site_not_checked))

    assert report.exit_code is SetupCheckExitCode.SUCCESS


def test_a_plan_site_that_is_not_checked_does_not_stop_reading_upstream_reviews(
    plan_site_not_checked: ScratchRepository,
):
    """
    Nor does it gate reading upstream reviews, once an upstream is named.
    """
    plan_site_not_checked.write(
        relative_path=ProjectLocation.PROJECT_STACK_CONFIGURATION,
        content=DatasetLocation.SCRATCH_FORK_STACK_CONFIGURATION.read_text(
            encoding="utf-8"
        ),
    )

    report = UpstreamReviews.gate(script=gate_script(plan_site_not_checked))

    assert report.exit_code is SetupCheckExitCode.SUCCESS


def test_reading_upstream_reviews_stops_without_a_named_upstream(
    check_setup_repository: ScratchRepository,
):
    """
    Reading upstream reviews needs an upstream named, so its gate requires one.
    """
    report = UpstreamReviews.gate(script=gate_script(check_setup_repository))

    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
    assert (
        report.results[SetupCheckName.STACK_UPSTREAM].status == CheckStatus.NEEDS_SETUP
    )


@pytest.mark.parametrize("skill", PLANNING_SKILLS)
def test_a_planning_skill_needs_no_named_upstream(
    check_setup_repository: ScratchRepository, skill: type[BasstlerSkill]
):
    """
    A planning skill runs in a project that names no upstream.
    """
    report = skill.gate(script=gate_script(check_setup_repository))

    assert report.exit_code is SetupCheckExitCode.SUCCESS


@pytest.mark.parametrize("skill", BasstlerSkill.every_skill())
def test_every_skill_stops_without_the_notes_branch(
    check_setup_repository: ScratchRepository,
    skill: type[BasstlerSkill],
    tmp_path: Path,
):
    """
    Every gated skill reads the notes branch, so a missing one stops each.
    """
    check_setup_repository.resolve_notes_remote_to(
        remote=initialize_bare_repository(tmp_path / "empty-remote.git")
    )

    report = skill.gate(script=gate_script(check_setup_repository))

    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
    assert report.results[SetupCheckName.NOTES_BRANCH].status == CheckStatus.NEEDS_SETUP


# %% a file that cannot be read


@pytest.mark.parametrize(
    ("check", "status"),
    [
        (SetupCheckName.SESSION_START_HOOK, CheckStatus.UNVERIFIED),
        (SetupCheckName.FEATURE_TIPS, CheckStatus.INFORMATIONAL),
    ],
    ids=["hook registrations", "user settings"],
)
def test_a_file_that_is_not_text_costs_its_own_row_only(
    check_setup_repository: ScratchRepository,
    check: SetupCheckName,
    status: CheckStatus,
    tmp_path: Path,
):
    """
    The row says the file was not checked; every other row stays as it was.
    """
    settings_directory = tmp_path / "claude-settings"
    settings_directory.mkdir()
    environment = {
        ClaudeCodeVariable.CONFIGURATION_DIRECTORY: str(settings_directory),
        ClaudeCodeVariable.REMOTE: "",
    }
    readable = run_check_setup(check_setup_repository, **environment)
    path = {
        SetupCheckName.SESSION_START_HOOK: check_setup_repository.plugin_root
        / PluginLocation.HOOK_REGISTRATIONS,
        SetupCheckName.FEATURE_TIPS: settings_directory
        / ClaudeCodeStateLocation.USER_SETTINGS,
    }[check]
    path.write_bytes(b"\xff " + PluginLocation.SESSION_START_SCRIPT.name.encode())

    report = run_check_setup(check_setup_repository, **environment)

    unreadable = report.results.pop(check)
    del readable.results[check]
    assert unreadable.status is status
    assert unreadable.detail.startswith(NOT_CHECKED_PREFIX)
    assert report.results == readable.results


# %% the command by itself


def run_setup_command(
    repository: ScratchRepository,
    *arguments: str,
    directory: Path,
    **environment_overrides: str,
) -> subprocess.CompletedProcess[str]:
    """
    Run ``basstler setup check``.

    :param repository: The repository whose plugin is checked.
    :param arguments: What the command is given.
    :param directory: Where it runs.
    :param environment_overrides: Variables to set for the run.
    :return: The finished command, which has a minute to end.
    """
    return subprocess.run(
        (
            sys.executable,
            "-m",
            PackageLocation.DIRECTORY.name,
            setup_app.name[0],
            "check",
            *arguments,
        ),
        cwd=directory,
        env=repository.runner_environment(
            **{
                BasstlerVariable.PLUGIN_ROOT: str(repository.plugin_root),
                **environment_overrides,
            }
        ),
        capture_output=True,
        encoding="utf-8",
        timeout=HangingCheck.seconds / 60,
    )


@pytest.mark.parametrize("names_project", [False, True], ids=["here", "by session"])
def test_the_command_refuses_outside_a_repository_as_the_script_does(
    check_setup_repository: ScratchRepository,
    outside_any_repository: Path,
    names_project: bool,
):
    """
    One line says why nothing was checked, whether the session names its project or the
    command runs where it is.
    """
    by_the_script = run_check_setup_outside(
        check_setup_repository, outside_any_repository
    )

    by_the_command = run_setup_command(
        check_setup_repository,
        directory=outside_any_repository,
        **{
            ClaudeCodeVariable.PROJECT_DIRECTORY: (
                str(outside_any_repository) if names_project else ""
            )
        },
    )

    # The script names the directory as Git Bash writes it on Windows, the command by its
    # native path.
    refusal = by_the_script.stderr.replace(
        BashPath(path=outside_any_repository).text, outside_any_repository.as_posix()
    )
    assert (by_the_command.stdout, by_the_command.stderr) == (
        by_the_script.stdout,
        refusal,
    )
    assert by_the_command.returncode == SetupCheckExitCode.NOT_IN_REPOSITORY


def test_a_check_that_hangs_does_not_hold_the_command(
    check_setup_repository: ScratchRepository,
):
    """
    The command prints every row and ends, though the check never answers.
    """
    time_limit_seconds = 5.0
    shutil.copytree(
        PlaybookSnippet.SETUP_CHECK_HANGING,
        check_setup_repository.project_root,
        dirs_exist_ok=True,
    )

    process = run_setup_command(
        check_setup_repository,
        "--time-limit-seconds",
        f"{time_limit_seconds}",
        directory=check_setup_repository.project_root,
        **{
            PythonVariable.IMPORT_PATH: os.fspath(
                Path(basstler_testing.__file__).parent.parent
            )
        },
    )

    report = SetupReport.from_completed_process(process=process)
    late = SummaryRow.from_lateness(
        summary_label=HangingCheck.check_name, deadline_seconds=time_limit_seconds
    )
    assert report.results[HangingCheck.check_name].detail == late.line


# %% interrupted while the notes arrive


@pytest.fixture
def slow_notes_repository(
    check_setup_repository: ScratchRepository,
) -> ScratchRepository:
    """
    :return: :func:`check_setup_repository`, with notes a slow remote takes long to send.
    """
    check_setup_repository.update_notes_branch_file(
        relative_path="incompressible.txt",
        content=random.Random(0).randbytes(1_000_000).hex(),
    )
    # Git otherwise unpacks so few objects one by one, without a pack.
    check_setup_repository.run_git(
        GitSubcommand.CONFIGURATION, GitConfigurationKey.FETCH_UNPACK_LIMIT, "1"
    )
    return check_setup_repository


def interrupted_command_environment(
    repository: ScratchRepository, *, temporary_directory: Path
) -> dict[str, str]:
    """
    :param repository: The clone the command runs in.
    :param temporary_directory: Where the command keeps its temporary files.
    :return: Every variable of a command to interrupt, whose playbook may name the
        tests' own components.
    """
    return repository.runner_environment(
        **{
            BasstlerVariable.PLUGIN_ROOT: repository.plugin_root.as_posix(),
            TemporaryDirectoryVariable.TEMPORARY_DIRECTORY: temporary_directory.as_posix(),
            PythonVariable.IMPORT_PATH: Path(
                basstler_testing.__file__
            ).parent.parent.as_posix(),
        }
    )


@dataclass(frozen=True, kw_only=True)
class InterruptedNotesFetch:
    """
    What interrupting a command in the middle of its notes fetch left.
    """

    command: InterruptedCommand
    """
    How the command ended.
    """

    has_fetched: bool
    """
    Whether the clone got the notes all the same.
    """

    leftovers: tuple[Path, ...]
    """
    The lock files in the clone, and everything in the temporary directory.
    """

    @classmethod
    def run(
        cls,
        *arguments: str,
        repository: ScratchRepository,
        temporary_directory: Path,
    ) -> InterruptedNotesFetch:
        """
        :param arguments: What Python runs, up to its end or the interruption.
        :param repository: The clone, whose notes are fetched from a slow remote.
        :param temporary_directory: Where the command keeps its temporary files.
        :return: What was left once everything the command started had ended.
        """
        temporary_directory.mkdir()
        git_directory = repository.project_root / ".git"
        upload_pack = SlowUploadPack(
            repository=repository.notes_remote_path, bytes_before_silence=sys.maxsize
        )
        with SlowTransport.LOCAL.serve(
            upload_pack=upload_pack, reader=repository.git
        ) as address:
            repository.run_git(
                GitSubcommand.CONFIGURATION,
                PersonalNotesSetting.REMOTE.git_config_key,
                address,
            )
            command = InterruptedCommand.run(
                [sys.executable, "-m", *arguments],
                directory=repository.project_root,
                environment=interrupted_command_environment(
                    repository, temporary_directory=temporary_directory
                ),
                is_underway=lambda: any(git_directory.glob("objects/pack/tmp_pack_*")),
            )
        fetched = repository.git.commit_or_none(
            revision=UnresolvedRevision(
                expression=FetchedBranchReference.PERSONAL_NOTES
            )
        )
        return cls(
            command=command,
            has_fetched=fetched is not None,
            leftovers=(
                *git_directory.rglob("*.lock"),
                *temporary_directory.iterdir(),
            ),
        )


SETUP_CHECK_ARGUMENTS = (PackageLocation.DIRECTORY.name, setup_app.name[0], "check")
"""
What Python runs for ``basstler setup check``.
"""


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows has no process group to interrupt"
)
@pytest.mark.parametrize(
    "arguments", [SETUP_CHECK_ARGUMENTS, (session_start.__name__,)]
)
def test_an_interrupted_command_stops_its_notes_fetch(
    arguments: tuple[str, ...],
    slow_notes_repository: ScratchRepository,
    tmp_path: Path,
):
    """
    It neither waits for the rest of the notes nor leaves git to fetch them.
    """
    interrupted = InterruptedNotesFetch.run(
        *arguments,
        repository=slow_notes_repository,
        temporary_directory=tmp_path / "temporary",
    )

    assert interrupted == InterruptedNotesFetch(
        command=InterruptedCommand(exit_status=INTERRUPTED_EXIT_STATUS, output=""),
        has_fetched=False,
        leftovers=(),
    )


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows has no process group to interrupt"
)
@pytest.mark.parametrize("interruptions", [1, 2])
@pytest.mark.parametrize(
    "arguments", [SETUP_CHECK_ARGUMENTS, (session_start.__name__,)]
)
def test_an_interrupted_command_leaves_a_check_that_hangs(
    arguments: tuple[str, ...],
    interruptions: int,
    check_setup_repository: ScratchRepository,
    tmp_path: Path,
):
    """
    What such a check waits for may never come, however often Ctrl-C is pressed.
    """
    project_root = check_setup_repository.project_root
    shutil.copytree(
        PlaybookSnippet.SETUP_CHECK_HANGING, project_root, dirs_exist_ok=True
    )
    announcement = project_root / AnnouncedHangingCheck.announcement_file

    interrupted = InterruptedCommand.run(
        [
            sys.executable,
            "-m",
            *arguments,
            "--time-limit-seconds"
            if arguments is SETUP_CHECK_ARGUMENTS
            else "--deadline-seconds",
            f"{HangingCheck.seconds}",
        ],
        directory=project_root,
        environment=interrupted_command_environment(
            check_setup_repository, temporary_directory=tmp_path
        ),
        is_underway=announcement.exists,
        interruptions=interruptions,
    )

    assert interrupted == InterruptedCommand(
        exit_status=INTERRUPTED_EXIT_STATUS, output=""
    )


# %% the rows as Windows ends them


def test_the_rows_of_a_python_on_windows_are_printed_as_bash_reads_them(
    check_setup_repository: ScratchRepository,
):
    """
    A carriage return would end up in the last field of each.
    """
    runner = check_setup_repository.hook_runner(
        script_path=check_setup_repository.plugin_root
        / SetupPluginLocation.SETUP_CHECK_SCRIPT
    )

    # As bytes, since reading text drops the carriage returns this is about.
    printed = subprocess.run(
        runner.command,
        cwd=check_setup_repository.project_root,
        env=runner.environment(
            overrides={
                **check_setup_repository.layout_variables,
                PythonVariable.IMPORT_PATH: os.fspath(DatasetLocation.WINDOWS_LINES),
            }
        ),
        capture_output=True,
    ).stdout.decode()

    assert [row.split("\t")[0] for row in printed.splitlines()] == list(SetupCheckName)
    assert "\r" not in printed


# %% the package cannot run the checks


@pytest.fixture
def package_that_cannot_run(
    check_setup_repository: ScratchRepository,
) -> ScratchRepository:
    """
    The scratch repository with a package whose setup checks cannot be imported, as one
    half installed.
    """
    check_setup_repository.replace_package_module(
        module=checks, stand_in=DatasetLocation.MODULE_FAILING_TO_IMPORT_STUB
    )
    return check_setup_repository


def test_a_package_that_cannot_run_leaves_every_check_saying_why(
    package_that_cannot_run: ScratchRepository,
):
    """
    Only the dependencies have an answer without it.
    """
    report = run_check_setup(package_that_cannot_run)

    dependencies_result = report.results.pop(SetupCheckName.PACKAGE_DEPENDENCIES)
    assert dependencies_result.status is CheckStatus.OK
    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
    assert {result.status for result in report.results.values()} == {
        CheckStatus.UNVERIFIED
    }
    assert all("half installed" in result.detail for result in report.results.values())


@pytest.mark.parametrize("output_encoding", ["utf-8", "cp1252"])
def test_what_a_package_without_the_command_prints_is_no_row(
    check_setup_repository: ScratchRepository, output_encoding: str
):
    """
    A release older than the command answers this way, in a box drawn with the characters
    the output's encoding has.
    """
    shutil.copytree(
        PlaybookSnippet.EMPTY, check_setup_repository.project_root, dirs_exist_ok=True
    )

    report = run_check_setup(
        check_setup_repository, **{InterpreterVariable.STREAM_ENCODING: output_encoding}
    )

    del report.results[SetupCheckName.PACKAGE_DEPENDENCIES]
    assert {result.detail for result in report.results.values()} == {
        f"{NOT_CHECKED_PREFIX}basstler setup check could not run: Unknown command "
        f'"{setup_app.name[0]}". - see the project\'s {ProjectLocation.PLAYBOOK.as_posix()}'
    }


def test_a_playbook_that_cannot_be_read_is_what_every_check_points_at(
    check_setup_repository: ScratchRepository,
):
    """
    Nothing is wrong with the package, which the dependencies' row says.
    """
    shutil.copytree(
        PlaybookSnippet.UNDECLARED,
        check_setup_repository.project_root,
        dirs_exist_ok=True,
    )

    report = run_check_setup(check_setup_repository)

    dependencies_result = report.results.pop(SetupCheckName.PACKAGE_DEPENDENCIES)
    assert dependencies_result.status is CheckStatus.OK
    assert all(
        result.detail.endswith(
            f" - see the project's {ProjectLocation.PLAYBOOK.as_posix()}"
        )
        for result in report.results.values()
    )


@pytest.mark.parametrize(
    "plugin_version", ["0.0.1", None], ids=["another-release", "no-release"]
)
def test_a_package_that_cannot_run_is_told_how_to_be_the_plugin_s_release(
    check_setup_repository: ScratchRepository, plugin_version: str | None
):
    """
    In the words of the command itself, whose row every other one points at.
    """
    check_setup_repository.detach_plugin_from_checkout()
    if plugin_version is not None:
        check_setup_repository.release_plugin_as(version=plugin_version)
    by_the_command = run_check_setup(
        check_setup_repository,
        requested_checks=frozenset({SetupCheckName.BASSTLER_VERSION}),
    )
    shutil.copytree(
        PlaybookSnippet.UNDECLARED,
        check_setup_repository.project_root,
        dirs_exist_ok=True,
    )

    report = run_check_setup(check_setup_repository)

    version_result = report.results.pop(SetupCheckName.BASSTLER_VERSION)
    in_python = by_the_command.results[SetupCheckName.BASSTLER_VERSION]
    # The script names the plugin as Git Bash writes it on Windows.
    plugin_root = check_setup_repository.plugin_root
    in_bash = version_result.detail.replace(
        BashPath(path=plugin_root).text, plugin_root.as_posix(), 1
    )
    assert version_result.status is in_python.status is CheckStatus.MISMATCHED
    assert in_bash == in_python.detail
    del report.results[SetupCheckName.PACKAGE_DEPENDENCIES]
    assert all(
        result.detail.endswith(f" - see {SetupCheckName.BASSTLER_VERSION}")
        for result in report.results.values()
    )


def test_dependencies_that_are_missing_are_what_every_check_points_at(
    package_that_cannot_run: ScratchRepository,
):
    """
    Their row says how to install them.
    """
    TextFile(path=package_that_cannot_run.package_declaration).write(
        text=TextFile(path=DatasetLocation.PARTLY_INSTALLED_PROJECT).read()
    )

    report = run_check_setup(package_that_cannot_run)

    dependencies_result = report.results.pop(SetupCheckName.PACKAGE_DEPENDENCIES)
    assert dependencies_result.status is CheckStatus.NEEDS_SETUP
    assert all(
        result.detail.endswith(f" - see {SetupCheckName.PACKAGE_DEPENDENCIES}")
        for result in report.results.values()
    )


def test_a_declaration_it_cannot_read_is_said_without_the_package(
    package_that_cannot_run: ScratchRepository,
):
    """
    Nothing is said to be installed.
    """
    TextFile(path=package_that_cannot_run.package_declaration).write(
        text="this is not toml\n"
    )

    report = run_check_setup(
        package_that_cannot_run,
        requested_checks=frozenset({SetupCheckName.PACKAGE_DEPENDENCIES}),
    )

    result = report.results[SetupCheckName.PACKAGE_DEPENDENCIES]
    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
    assert result.status is CheckStatus.UNVERIFIED
    assert result.detail.startswith(NOT_CHECKED_PREFIX)


def test_an_install_under_way_is_said_while_the_package_cannot_run(
    package_that_cannot_run: ScratchRepository, running_shell_process_id: int
):
    """
    The reader waits for it rather than installing the package themselves.
    """
    mark_an_install_in_progress(package_that_cannot_run, running_shell_process_id)

    report = run_check_setup(
        package_that_cannot_run,
        requested_checks=frozenset({SetupCheckName.PACKAGE_DEPENDENCIES}),
    )

    result = report.results[SetupCheckName.PACKAGE_DEPENDENCIES]
    assert result.status is CheckStatus.IN_PROGRESS
    assert str(running_shell_process_id) in result.detail


def test_the_dependencies_are_said_alike_with_and_without_the_package(
    check_setup_repository: ScratchRepository,
):
    """
    The command words the row where all is installed, the shell configuration elsewhere.
    """
    requested = frozenset({SetupCheckName.PACKAGE_DEPENDENCIES})
    by_the_command = run_check_setup(check_setup_repository, requested_checks=requested)
    check_setup_repository.replace_package_module(
        module=checks, stand_in=DatasetLocation.MODULE_FAILING_TO_IMPORT_STUB
    )

    report = run_check_setup(check_setup_repository, requested_checks=requested)

    assert report.exit_code is by_the_command.exit_code
    # Each names the interpreter last, one as it was started and one as it runs.
    in_bash, in_python = (
        answer.results[SetupCheckName.PACKAGE_DEPENDENCIES].detail.rpartition(" ")[0]
        for answer in (report, by_the_command)
    )
    assert in_bash == in_python


def test_an_argument_is_refused_without_the_package(
    package_that_cannot_run: ScratchRepository,
):
    """
    A caller's mistake is never taken for a clone that is not set up.
    """
    result = package_that_cannot_run.run_hook_script(
        "--no-such-argument", script_name=SetupPluginLocation.SETUP_CHECK_SCRIPT.name
    )

    assert (result.returncode, result.stdout) == (SetupCheckExitCode.USAGE, "")
