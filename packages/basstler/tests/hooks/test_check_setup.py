"""
Integration tests for check-setup.sh's per-check reporting and exit code.

Run against a scratch project root with a local bare repository standing in for the
personal-notes remote - no network access or real personal-notes branch involved.
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from importlib.metadata import version
from pathlib import Path

import pytest

from basstler.bash import Bash
from basstler.environment import EnvironmentFlag, UserDirectoryVariable
from basstler.exit_codes import SetupCheckExitCode
from basstler.github.stack_configuration import StackSetting
from basstler.locations import (
    BasstlerVariable,
    ClaudeCodeStateLocation,
    ClaudeCodeVariable,
    PackageLocation,
    PluginLocation,
    ProjectLocation,
    RepositoryStateLocation,
)
from basstler.setup import dependencies, steps
from basstler.setup.feature_tips import FeatureTipsSetup
from basstler.setup.inspection import setup_app
from basstler.setup.locations import SetupPluginLocation, SetupUserDataLocation
from basstler.plan_site.locations import SiteWorkflowLocation, SiteProjectLocation
from basstler.personal_notes import access
from basstler.plan_site import build_start, dispatch_check, publication
from basstler.plan_site.dispatch_check import UNVERIFIED_PREFIX
from basstler.plan_site.hub import HubFileKey
from basstler.playbook.session_start import NOT_CHECKED_PREFIX
from basstler.plugin_root import PluginRoot
from basstler.shell_configuration import PersonalNotesSetting
from basstler.text_file import TextFile
from basstler.setup.gate import BasstlerSkill, UpstreamReviews
from basstler.setup.report import (
    CheckResult,
    CheckStatus,
    InspectedClone,
    SetupCheckName,
    SetupCheckScript,
    SetupReport,
)
from basstler_testing.constants.environment import (
    ConfigurationVariable,
    ScrubbedEnvironmentPrefix,
)
from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.project_declaration import ProjectDeclaration
from basstler_testing.scratch_repository import (
    SCRATCH_IDENTITY,
    ScratchRepository,
    SetupPrerequisiteFile,
    initialize_bare_repository,
)
from basstler_testing.script_runner import BashScriptRunner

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
    check_setup_repository.run_git("config", "claude.personalNotesPath", other_notes)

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
        content=f"{HubFileKey.SITE_URL}: {site_url}\n",
    )

    report = run_check_setup(check_setup_repository)

    plan_site = report.results[SetupCheckName.PLAN_SITE]
    assert plan_site.status == CheckStatus.INFORMATIONAL
    assert site_url in plan_site.detail
    assert publication.__name__ in plan_site.detail


def test_a_dispatch_workflow_whose_runs_cannot_be_read_is_not_verified(
    check_setup_repository: ScratchRepository,
):
    """A dispatch workflow whose runs cannot be read is not verified."""
    check_setup_repository.update_notes_branch_file(
        relative_path=SiteWorkflowLocation.PLAN_SITE_DISPATCH,
        content="name: Plan site dispatch\n",
    )

    report = run_check_setup(check_setup_repository)

    plan_site = report.results[SetupCheckName.PLAN_SITE]
    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
    assert plan_site.status == CheckStatus.UNVERIFIED
    assert plan_site.detail.startswith(UNVERIFIED_PREFIX)
    assert publication.__name__ in plan_site.detail


# %% the notes repository


def add_notes_access_stub(
    repository: ScratchRepository, stub: DatasetLocation
) -> ScratchRepository:
    """
    Make the scratch repository's notes access command print what a stand-in prints.

    :param repository: The scratch repository, fully set up.
    :param stub: The module whose output replaces the notes access command's.
    :return: The same repository.
    """
    repository.replace_package_module(module=access, stand_in=stub)
    return repository


def test_a_notes_repository_the_session_cannot_reach_needs_setup(
    check_setup_repository: ScratchRepository,
):
    """A notes repository the session cannot reach needs setup."""
    add_notes_access_stub(check_setup_repository, DatasetLocation.NOTES_ACCESS_STUB)

    report = run_check_setup(check_setup_repository)

    reached = report.results[SetupCheckName.NOTES_REPOSITORY_ACCESS]
    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
    assert reached.status == CheckStatus.NEEDS_SETUP
    assert reached.detail == access.__name__


def test_a_notes_repository_the_session_reaches_passes(
    check_setup_repository: ScratchRepository,
):
    """A notes repository the session reaches passes."""
    add_notes_access_stub(
        check_setup_repository, DatasetLocation.NOTES_ACCESS_REACHED_STUB
    )

    report = run_check_setup(check_setup_repository)

    assert (
        report.results[SetupCheckName.NOTES_REPOSITORY_ACCESS].status == CheckStatus.OK
    )


def test_a_notes_access_check_that_fails_is_reported_unverified_with_its_error(
    check_setup_repository: ScratchRepository,
):
    """
    A check that crashed has not found that the session reaches the notes repository.
    """
    add_notes_access_stub(
        check_setup_repository, DatasetLocation.NOTES_ACCESS_FAILS_STUB
    )

    report = run_check_setup(check_setup_repository)

    reached = report.results[SetupCheckName.NOTES_REPOSITORY_ACCESS]
    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
    assert reached.status == CheckStatus.UNVERIFIED
    assert "the notes remote names no repository" in reached.detail


# %% the plan site access


def add_build_start_stub(
    repository: ScratchRepository, stub: DatasetLocation
) -> ScratchRepository:
    """
    Make the scratch repository's build start command print what a stand-in prints,
    and record a plan site for it.

    :param repository: The scratch repository, fully set up.
    :param stub: The module whose output replaces the build start command's.
    :return: The same repository.
    """
    repository.update_notes_branch_file(
        relative_path=SiteProjectLocation.PLAN_HUB,
        content=f"{HubFileKey.SITE_URL}: https://an-owner.github.io/plans/\n",
    )
    repository.replace_package_module(module=build_start, stand_in=stub)
    return repository


def test_a_build_start_answer_in_windows_lines_is_one_row(
    check_setup_repository: ScratchRepository,
):
    """
    Python on Windows ends each line it prints with a carriage return, which must not
    split the answer into rows the report cannot read.
    """
    add_build_start_stub(
        check_setup_repository,
        DatasetLocation.BUILD_START_NEEDS_ACCESS_WINDOWS_LINES_STUB,
    )

    report = run_check_setup(
        check_setup_repository, **{ClaudeCodeVariable.REMOTE: EnvironmentFlag.TRUE}
    )

    assert (
        report.results[SetupCheckName.PLAN_SITE_ACCESS].status
        == CheckStatus.NEEDS_SETUP
    )


def test_a_cloud_session_that_cannot_start_the_build_needs_setup(
    check_setup_repository: ScratchRepository,
):
    """A cloud session that cannot start the build needs setup."""
    add_build_start_stub(
        check_setup_repository, DatasetLocation.BUILD_START_NEEDS_ACCESS_STUB
    )

    report = run_check_setup(
        check_setup_repository, **{ClaudeCodeVariable.REMOTE: EnvironmentFlag.TRUE}
    )

    access = report.results[SetupCheckName.PLAN_SITE_ACCESS]
    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
    assert access.status == CheckStatus.NEEDS_SETUP
    assert "\n" not in access.detail
    assert "an-owner/the-site" in access.detail


def test_a_cloud_session_that_can_start_the_build_passes(
    check_setup_repository: ScratchRepository,
):
    """A cloud session that can start the build passes."""
    add_build_start_stub(
        check_setup_repository, DatasetLocation.BUILD_START_HAS_ACCESS_STUB
    )

    report = run_check_setup(
        check_setup_repository, **{ClaudeCodeVariable.REMOTE: EnvironmentFlag.TRUE}
    )

    assert report.results[SetupCheckName.PLAN_SITE_ACCESS].status == CheckStatus.OK


@pytest.mark.parametrize("in_cloud_session", [True, False], ids=["cloud", "local"])
def test_an_access_check_that_fails_is_reported_unverified_with_its_error(
    check_setup_repository: ScratchRepository, in_cloud_session: bool
):
    """
    A session without a GitHub token cannot tell whether it can start the build.
    """
    add_build_start_stub(check_setup_repository, DatasetLocation.BUILD_START_FAILS_STUB)

    report = run_check_setup(
        check_setup_repository,
        **{ClaudeCodeVariable.REMOTE: str(in_cloud_session).lower()},
    )

    access = report.results[SetupCheckName.PLAN_SITE_ACCESS]
    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
    assert access.status == CheckStatus.UNVERIFIED
    assert access.detail.startswith(UNVERIFIED_PREFIX)
    assert "no GitHub token was found" in access.detail


def test_a_local_session_that_cannot_start_the_build_gets_the_issue_and_the_fix(
    check_setup_repository: ScratchRepository,
):
    """A local session that cannot start the build gets the issue and the fix."""
    add_build_start_stub(
        check_setup_repository, DatasetLocation.BUILD_START_NEEDS_ACCESS_STUB
    )

    report = run_check_setup(check_setup_repository)

    access = report.results[SetupCheckName.PLAN_SITE_ACCESS]
    assert access.status == CheckStatus.INFORMATIONAL
    assert "cannot start the build in an-owner/the-site" in access.detail
    assert "Attach it" in access.detail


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
    repository.run_git("remote", "add", "upstream", str(repository.notes_remote_path))
    repository.run_git("fetch", "--quiet", "upstream")
    repository.run_git(
        "branch", f"--set-upstream-to=upstream/{ScratchBranch.PERSONAL_NOTES}"
    )
    repository.resolve_notes_remote_to(
        remote=initialize_bare_repository(tmp_path / "without-notes.git")
    )

    report = run_check_setup(repository)

    assert report.results[SetupCheckName.NOTES_BRANCH].status == CheckStatus.OK
    access = report.results[SetupCheckName.PLAN_SITE_ACCESS]
    assert access.status == CheckStatus.INFORMATIONAL


def add_dispatch_check_stub(
    repository: ScratchRepository, stub: DatasetLocation
) -> ScratchRepository:
    """
    Give the scratch repository a dispatch workflow on its notes branch, and make its
    dispatch check print what a stand-in prints.

    check-setup.sh runs the check in a process of its own, which imports it from the
    scratch checkout, so the stand-in replaces the module's file there.

    :param repository: The scratch repository, fully set up.
    :param stub: The module whose output replaces the dispatch check's.
    :return: The same repository.
    """
    repository.update_notes_branch_file(
        relative_path=SiteWorkflowLocation.PLAN_SITE_DISPATCH,
        content="name: Plan site dispatch\n",
    )
    repository.replace_package_module(module=dispatch_check, stand_in=stub)
    return repository


@pytest.fixture
def dispatch_needing_setup(
    check_setup_repository: ScratchRepository,
) -> ScratchRepository:
    """
    The scratch repository whose dispatch check reports that it needs setup.
    """
    return add_dispatch_check_stub(
        check_setup_repository, DatasetLocation.DISPATCH_CHECK_NEEDS_SETUP_STUB
    )


@pytest.fixture
def dispatch_with_other_repository(
    check_setup_repository: ScratchRepository,
) -> ScratchRepository:
    """
    The scratch repository whose dispatch check reports its own repository as starting
    the build and a second repository as informational.
    """
    return add_dispatch_check_stub(
        check_setup_repository,
        DatasetLocation.DISPATCH_CHECK_WITH_OTHER_REPOSITORY_STUB,
    )


def test_a_dispatch_workflow_is_reported_as_its_runs_say(
    dispatch_needing_setup: ScratchRepository,
):
    """A dispatch workflow is reported as its runs say."""
    report = run_check_setup(dispatch_needing_setup)

    assert report.exit_code is SetupCheckExitCode.SETUP_INCOMPLETE
    assert report.results[SetupCheckName.PLAN_SITE].status == CheckStatus.NEEDS_SETUP


def test_every_other_repository_on_the_plan_site_gets_a_row_of_its_own(
    dispatch_with_other_repository: ScratchRepository,
):
    """Every other repository on the plan site gets a row of its own."""
    report = run_check_setup(dispatch_with_other_repository)

    assert report.results[SetupCheckName.PLAN_SITE].status == CheckStatus.OK
    assert report.repository_results == [
        CheckResult(
            status=CheckStatus.INFORMATIONAL,
            detail="another repository's latest run failed",
        )
    ]


def test_a_repository_row_never_fails_the_run(
    dispatch_with_other_repository: ScratchRepository,
):
    """A repository row never fails the run."""
    report = run_check_setup(
        dispatch_with_other_repository,
        requested_checks=frozenset({SetupCheckName.PLAN_SITE}),
    )

    assert report.exit_code is SetupCheckExitCode.SUCCESS


def test_a_repository_row_is_not_printed_when_the_plan_site_is_not_requested(
    dispatch_with_other_repository: ScratchRepository,
):
    """A repository row is not printed when the plan site is not requested."""
    report = run_check_setup(
        dispatch_with_other_repository,
        requested_checks=frozenset({SetupCheckName.NOTES_FILE}),
    )

    assert report.repository_results == []


def test_the_dispatch_workflow_path_matches_the_shell_configuration(
    check_setup_repository: ScratchRepository,
):
    """The dispatch workflow path matches the shell configuration."""
    assert (
        check_setup_repository.configuration_value(
            variable_name="PLAN_SITE_DISPATCH_WORKFLOW_PATH"
        )
        == Path(SiteWorkflowLocation.PLAN_SITE_DISPATCH).as_posix()
    )


# %% the package's version


def test_the_latest_release_is_reported_beside_the_installed_package(
    check_setup_repository: ScratchRepository,
):
    """The latest release is reported beside the installed package."""
    latest_release = "v0.10.0"
    check_setup_repository.run_git("tag", latest_release)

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
    check_setup_repository.run_git("config", "user.name", "Somebody Else")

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
    check_setup_repository.run_git("remote", "add", "notes", url)
    check_setup_repository.run_git(
        "config",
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
    repository.run_git("config", "--unset", PersonalNotesSetting.REMOTE.git_config_key)
    record = Path(
        repository.configuration_value(
            variable_name=ConfigurationVariable.NOTES_REPOSITORY_RECORD
        )
    )
    record.parent.mkdir(parents=True, exist_ok=True)
    TextFile(path=record).write(text=f"{repository.notes_remote_path}\n")
    source = repository.configuration_value(
        variable_name=ConfigurationVariable.NOTES_REMOTE_SOURCE
    )

    report = run_check_setup(repository)

    assert report.results[SetupCheckName.NOTES_REMOTE].detail == (
        f"{repository.notes_remote_path} (from {source})"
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
    assert (
        BashPath(
            path=check_setup_repository.plugin_root / SetupPrerequisiteFile.PLAN_SCHEMA
        ).text
        in report.results[SetupCheckName.TOOLING_FILES].detail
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
        == CheckStatus.NEEDS_SETUP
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
    dispatch_needing_setup: ScratchRepository,
):
    """A failing unrequested check does not fail the requested one."""
    dispatch_needing_setup.write(
        relative_path=ProjectLocation.PROJECT_STACK_CONFIGURATION,
        content=DatasetLocation.SCRATCH_FORK_STACK_CONFIGURATION.read_text(
            encoding="utf-8"
        ),
    )

    report = run_check_setup(
        dispatch_needing_setup,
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
def test_a_plan_site_needing_setup_does_not_stop_a_planning_skill(
    dispatch_needing_setup: ScratchRepository, skill: type[BasstlerSkill]
):
    """
    The row that sent every skill into the setup no longer gates a planning skill.
    """
    report = skill.gate(script=gate_script(dispatch_needing_setup))

    assert report.exit_code is SetupCheckExitCode.SUCCESS


def test_a_plan_site_needing_setup_does_not_stop_reading_upstream_reviews(
    dispatch_needing_setup: ScratchRepository,
):
    """
    Nor does it gate reading upstream reviews, once an upstream is named.
    """
    dispatch_needing_setup.write(
        relative_path=ProjectLocation.PROJECT_STACK_CONFIGURATION,
        content=DatasetLocation.SCRATCH_FORK_STACK_CONFIGURATION.read_text(
            encoding="utf-8"
        ),
    )

    report = UpstreamReviews.gate(script=gate_script(dispatch_needing_setup))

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


# %% the command answering the same


def break_everything_checked_in_process(repository: ScratchRepository) -> None:
    """
    Make every check ``basstler setup check`` answers without the script need setup.

    :param repository: The fixture-built scratch repository, whose plugin and project
        are changed.
    """
    for path in (
        repository.plugin_root / SetupPrerequisiteFile.PLUGIN_MANIFEST,
        repository.plugin_root / SetupPrerequisiteFile.PLAN_SCHEMA,
        repository.plugin_root / PluginLocation.HOOK_REGISTRATIONS,
        repository.project_root / ".gitignore",
        repository.project_root / ProjectLocation.LOCAL_INSTRUCTIONS,
    ):
        path.unlink()


@dataclass(frozen=True, kw_only=True)
class SetupCheckRuns:
    """
    The same clone checked by the command and by the script.
    """

    command: subprocess.CompletedProcess[str]
    """
    The finished ``basstler setup check``.
    """

    script: subprocess.CompletedProcess[str]
    """
    The finished check-setup.sh, its paths written the way the command writes them.
    """

    @classmethod
    def in_directory(
        cls, *, repository: ScratchRepository, directory: Path, **environment: str
    ) -> SetupCheckRuns:
        """
        :param repository: The repository whose plugin and home are used.
        :param directory: The directory both run in.
        :param environment: The variables both run with on top of the repository's own;
            an empty one counts as unset.
        :return: Both finished runs.
        """
        script_path = repository.plugin_root / SetupPluginLocation.SETUP_CHECK_SCRIPT
        variables = repository.runner_environment(
            **{
                BasstlerVariable.PLUGIN_ROOT: str(repository.plugin_root),
                **environment,
            }
        )
        script, command = (
            subprocess.run(
                arguments,
                cwd=directory,
                env=variables,
                capture_output=True,
                encoding="utf-8",
            )
            for arguments in (
                Bash.locate(environment=variables).command(script_path),
                (sys.executable, "-m", "basstler", setup_app.name[0], "check"),
            )
        )
        # The script names its interpreter as a session calls it and a directory as Git
        # Bash writes it on Windows; the command names both by their native path.
        script_interpreter = repository.configuration_value(
            variable_name=ConfigurationVariable.PYTHON
        )
        interpreter = Path(sys.executable).as_posix()
        output, command_output = (
            run.stdout.replace(
                f"installed for {script_interpreter}", f"installed for {interpreter}"
            ).replace(
                f" {script_interpreter} -m {steps.__name__}",
                f" {interpreter} -m {steps.__name__}",
            )
            for run in (script, command)
        )
        error_output = script.stderr
        for path in (repository.checkout_root, repository.project_root, directory):
            output = output.replace(BashPath(path=path).text, path.as_posix())
            error_output = error_output.replace(
                BashPath(path=path).text, path.as_posix()
            )
        return cls(
            command=subprocess.CompletedProcess(
                args=command.args,
                returncode=command.returncode,
                stdout=command_output,
                stderr=command.stderr,
            ),
            script=subprocess.CompletedProcess(
                args=script.args,
                returncode=script.returncode,
                stdout=output,
                stderr=error_output,
            ),
        )


@pytest.mark.parametrize("is_set_up", [True, False], ids=["set up", "not set up"])
def test_the_command_prints_the_script_s_rows(
    check_setup_repository: ScratchRepository, is_set_up: bool
):
    """
    Until the script calls the command, a check answered by both says the same in both.
    """
    if not is_set_up:
        break_everything_checked_in_process(check_setup_repository)

    runs = SetupCheckRuns.in_directory(
        repository=check_setup_repository, directory=check_setup_repository.project_root
    )

    assert runs.command.stdout.splitlines() == runs.script.stdout.splitlines()
    assert (
        runs.command.returncode
        == runs.script.returncode
        == (
            SetupCheckExitCode.SUCCESS
            if is_set_up
            else SetupCheckExitCode.SETUP_INCOMPLETE
        )
    )


def keep_notes_on_an_empty_remote(repository: ScratchRepository) -> None:
    """
    Give the clone a notes remote without a notes branch.
    """
    repository.resolve_notes_remote_to(
        remote=initialize_bare_repository(repository.project_root.parent / "empty.git")
    )


def keep_notes_on_the_tracked_remote(repository: ScratchRepository) -> None:
    """
    Leave the notes branch to the remote the current branch tracks.
    """
    keep_notes_on_an_empty_remote(repository)
    repository.add_remote(name="mine", url=str(repository.notes_remote_path))
    repository.run_git("push", "--quiet", "--set-upstream", "mine", ScratchBranch.WORK)


def forget_the_notes_remote(repository: ScratchRepository) -> None:
    """
    Leave the notes to the default remote, which the clone does not have.
    """
    repository.run_git("config", "--unset", PersonalNotesSetting.REMOTE.git_config_key)


def follow_a_pointer(repository: ScratchRepository) -> None:
    """
    Name the notes remote in the record session start keeps of origin's pointer.
    """
    forget_the_notes_remote(repository)
    record = repository.git.repository_state_path(
        location=RepositoryStateLocation.NOTES_REPOSITORY_RECORD
    )
    record.parent.mkdir(parents=True, exist_ok=True)
    TextFile(path=record).write(text=f"{repository.notes_remote_path.as_posix()}\n")


def name_the_upstream_in_the_notes(repository: ScratchRepository) -> None:
    """
    Name the upstream in the personal ``stack.toml``.
    """
    repository.update_notes_branch_file(
        relative_path=ProjectLocation.PERSONAL_STACK_CONFIGURATION,
        content=f'{StackSetting.UPSTREAM_REPOSITORY} = "someone/project"\n',
    )


def name_the_upstream_in_the_project(repository: ScratchRepository) -> None:
    """
    Name the upstream in the project's own ``stack.toml``.
    """
    repository.write(
        relative_path=ProjectLocation.PROJECT_STACK_CONFIGURATION,
        content=f'{StackSetting.UPSTREAM_REPOSITORY} = "someone/project"\n',
    )


def detach_the_head(repository: ScratchRepository) -> None:
    """
    Leave the clone on a commit, with no branch to track a remote.
    """
    repository.run_git("checkout", "--quiet", "--detach")


def lose_the_notes_file(repository: ScratchRepository) -> None:
    """
    Name a notes file the notes branch does not have.
    """
    repository.run_git(
        "config", PersonalNotesSetting.PATH.git_config_key, "other notes.md"
    )


@pytest.mark.parametrize(
    "arrange",
    [
        keep_notes_on_an_empty_remote,
        keep_notes_on_the_tracked_remote,
        forget_the_notes_remote,
        follow_a_pointer,
        name_the_upstream_in_the_notes,
        name_the_upstream_in_the_project,
        detach_the_head,
        lose_the_notes_file,
    ],
)
def test_the_command_prints_the_script_s_rows_wherever_the_notes_are(
    check_setup_repository: ScratchRepository,
    arrange: Callable[[ScratchRepository], None],
):
    """
    Every row, of the checks answered here and of those they decide, is the script's.
    """
    arrange(check_setup_repository)

    runs = SetupCheckRuns.in_directory(
        repository=check_setup_repository, directory=check_setup_repository.project_root
    )

    assert runs.command.stdout.splitlines() == runs.script.stdout.splitlines()
    assert runs.command.returncode == runs.script.returncode


def test_the_command_says_an_install_is_under_way_as_the_script_does(
    check_setup_repository: ScratchRepository, running_shell_process_id: int
):
    """
    Every requirement is there, and the clone is still not set up until the install ends.
    """
    mark_an_install_in_progress(check_setup_repository, running_shell_process_id)

    runs = SetupCheckRuns.in_directory(
        repository=check_setup_repository, directory=check_setup_repository.project_root
    )

    assert runs.command.stdout.splitlines() == runs.script.stdout.splitlines()
    assert (
        SetupReport.from_completed_process(process=runs.command)
        .results[SetupCheckName.PACKAGE_DEPENDENCIES]
        .status
        is CheckStatus.IN_PROGRESS
    )
    assert (
        runs.command.returncode
        == runs.script.returncode
        == SetupCheckExitCode.SETUP_INCOMPLETE
    )


def test_the_command_prints_a_row_for_every_other_repository_as_the_script_does(
    dispatch_with_other_repository: ScratchRepository,
):
    """
    The rows about other repositories come after the fixed ones.
    """
    runs = SetupCheckRuns.in_directory(
        repository=dispatch_with_other_repository,
        directory=dispatch_with_other_repository.project_root,
    )

    assert runs.command.stdout.splitlines() == runs.script.stdout.splitlines()
    assert SetupReport.from_completed_process(
        process=runs.command
    ).repository_results == [
        CheckResult(
            status=CheckStatus.INFORMATIONAL,
            detail="another repository's latest run failed",
        )
    ]


# %% the command where a file cannot be read


@dataclass(frozen=True, kw_only=True)
class UnreadableFile:
    """
    A file the setup checks read, and what each caller reports where it is not text.
    """

    check: SetupCheckName
    """
    The one check that reads it.
    """

    script_status: CheckStatus
    """
    What check-setup.sh reports.
    """

    command_status: CheckStatus
    """
    What the command reports.
    """

    command_exit_code: SetupCheckExitCode
    """
    What the command exits with where everything else is set up.
    """


@pytest.mark.parametrize(
    "unreadable",
    [
        UnreadableFile(
            check=SetupCheckName.SESSION_START_HOOK,
            script_status=CheckStatus.OK,
            command_status=CheckStatus.UNVERIFIED,
            command_exit_code=SetupCheckExitCode.SETUP_INCOMPLETE,
        ),
        UnreadableFile(
            check=SetupCheckName.FEATURE_TIPS,
            script_status=CheckStatus.INFORMATIONAL,
            command_status=CheckStatus.INFORMATIONAL,
            command_exit_code=SetupCheckExitCode.SUCCESS,
        ),
    ],
    ids=["hook registrations", "user settings"],
)
def test_the_command_says_a_file_was_not_checked_in_its_own_row_only(
    check_setup_repository: ScratchRepository,
    unreadable: UnreadableFile,
    tmp_path: Path,
):
    """
    Every other row is the script's, which guesses about the file or words it otherwise.
    """
    settings_directory = tmp_path / "claude-settings"
    settings_directory.mkdir()
    path = {
        SetupCheckName.SESSION_START_HOOK: check_setup_repository.plugin_root
        / PluginLocation.HOOK_REGISTRATIONS,
        SetupCheckName.FEATURE_TIPS: settings_directory
        / ClaudeCodeStateLocation.USER_SETTINGS,
    }[unreadable.check]
    path.write_bytes(b"\xff " + PluginLocation.SESSION_START_SCRIPT.name.encode())

    runs = SetupCheckRuns.in_directory(
        repository=check_setup_repository,
        directory=check_setup_repository.project_root,
        **{
            ClaudeCodeVariable.CONFIGURATION_DIRECTORY: str(settings_directory),
            ClaudeCodeVariable.REMOTE: "",
        },
    )

    command_report, script_report = (
        SetupReport.from_completed_process(process=run)
        for run in (runs.command, runs.script)
    )
    command_result = command_report.results.pop(unreadable.check)
    script_result = script_report.results.pop(unreadable.check)
    assert command_report.results == script_report.results
    assert (command_result.status, script_result.status) == (
        unreadable.command_status,
        unreadable.script_status,
    )
    assert command_result.detail.startswith(NOT_CHECKED_PREFIX)
    assert command_report.exit_code is unreadable.command_exit_code


# %% the command outside a git work tree


@pytest.mark.parametrize("names_project", [False, True])
def test_the_command_refuses_outside_a_repository_as_the_script_does(
    check_setup_repository: ScratchRepository,
    outside_any_repository: Path,
    names_project: bool,
):
    """
    One line says why nothing was checked, whether the session names its project or the
    command runs where it is.
    """
    runs = SetupCheckRuns.in_directory(
        repository=check_setup_repository,
        directory=outside_any_repository,
        **{
            ClaudeCodeVariable.PROJECT_DIRECTORY: (
                str(outside_any_repository) if names_project else ""
            )
        },
    )

    assert (runs.command.stdout, runs.command.stderr, runs.command.returncode) == (
        runs.script.stdout,
        runs.script.stderr,
        SetupCheckExitCode.NOT_IN_REPOSITORY,
    )
    assert runs.script.returncode == SetupCheckExitCode.NOT_IN_REPOSITORY
