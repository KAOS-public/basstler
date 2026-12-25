"""
Tests for :mod:`basstler.plan_site.build_start`: starting the plan site's build with the
session's own credential.
"""

from __future__ import annotations

from collections.abc import Callable
from http import HTTPStatus

import pytest

import basstler.plan_site.build_start
from basstler.markdown_code_block import CodeBlockLanguage
from basstler.github.credential import GitHubCommand
from basstler.github.repository import Repository
from basstler_testing.constants.stack import RemoteName
from basstler.session_tool import BuiltInTool, CloudSessionTool
from basstler.github.repository_details import RepositoryDetailsRead
from basstler.github.workflow_run import WorkflowDispatch
from basstler.locations import WorkflowLocation
from basstler.maintenance.landed_closing_follow_up import LandedClosingFollowUps
from basstler.plan_site.build_start import (
    BUILD_START_COMMAND,
    NO_SITE_REPOSITORY,
    BuildStart,
    BuildStartExitCode,
    PlanSiteRebuild,
    SiteAccess,
    check_access,
    recorded_site,
    start_build,
    start_recorded_build,
)
from basstler.locations import ClaudeCodeVariable
from basstler.environment import EnvironmentFlag
from basstler.git.commands import GitCommandFailed, GitCommandRunner
from basstler.git.environment import GitBasstlerVariable
from basstler.network_timeout import NETWORK_TIMEOUT
from basstler.plan_site.site_repository import SiteRepository

from .site_answering_client import SITE_DETAILS, SiteAnsweringClient

SITE = SiteRepository(repository=Repository.parse(text="an-owner/plans"))
"""
The site repository whose build is started.
"""

ANOTHER_COMMAND = "python -m another.command"
"""
A command other than the build start to run once the site repository is reached.
"""

# %% starting the build


def test_the_build_is_dispatched_on_the_site_s_default_branch():
    """
    The dispatch runs the build on the branch GitHub reports as the default.
    """
    client = SiteAnsweringClient()

    attempt = BuildStart.attempt(site=SITE, client=client)

    assert attempt.started
    assert client.writes == [
        WorkflowDispatch(
            repository=SITE.repository,
            workflow_path=WorkflowLocation.PLAN_SITE,
            ref=RepositoryDetailsRead(repository=SITE.repository)
            .parse(body=SITE_DETAILS)
            .default_branch.name,
        )
    ]


def test_a_refused_site_repository_dispatches_nothing():
    """
    When reading the site repository is refused, no dispatch is sent.
    """
    client = SiteAnsweringClient(refusal=HTTPStatus.FORBIDDEN)

    attempt = BuildStart.attempt(site=SITE, client=client)

    assert not attempt.started
    assert client.writes == []


def test_a_cloud_session_is_told_to_attach_the_site_repository_and_ask_if_refused():
    """
    A cloud session is told to attach the site repository, and to ask the user if that
    is refused.
    """
    client = SiteAnsweringClient(refusal=HTTPStatus.FORBIDDEN)

    description = BuildStart.attempt(site=SITE, client=client).describe(
        in_cloud_session=True
    )

    assert CloudSessionTool.ATTACH_REPOSITORY in description
    assert BuiltInTool.ASK_USER in description
    assert SITE.repository.name in description


def test_a_local_session_is_not_told_to_attach_a_repository():
    """
    A local session is told to log ``gh`` in, not to attach a repository.
    """
    client = SiteAnsweringClient(refusal=HTTPStatus.FORBIDDEN)

    description = BuildStart.attempt(site=SITE, client=client).describe(
        in_cloud_session=False
    )

    assert CloudSessionTool.ATTACH_REPOSITORY not in description
    assert GitHubCommand.LOG_IN in description


def test_a_refused_site_repository_is_reported():
    """
    The refusal that stopped the build is in what is printed.
    """
    client = SiteAnsweringClient(refusal=HTTPStatus.FORBIDDEN)

    attempt = BuildStart.attempt(site=SITE, client=client)

    assert attempt.response.failure.error_message() in attempt.describe(
        in_cloud_session=False
    )


def test_a_local_session_is_shown_the_command_in_a_bash_block_of_its_own():
    """
    The command to run is on its own line inside a fenced bash block.
    """
    client = SiteAnsweringClient(refusal=HTTPStatus.FORBIDDEN)

    description = BuildStart.attempt(site=SITE, client=client).describe(
        in_cloud_session=False
    )

    assert description.endswith(
        "\n" + CodeBlockLanguage.BASH.fenced(content=GitHubCommand.LOG_IN)
    )


@pytest.mark.parametrize("in_cloud_session", [True, False])
def test_a_build_that_did_not_start_names_the_command_that_starts_it_again(
    in_cloud_session: bool,
):
    """
    Saving the plan again changes nothing and so starts no build: the retry has to be
    this command itself.
    """
    client = SiteAnsweringClient(refusal=HTTPStatus.FORBIDDEN)

    description = BuildStart.attempt(site=SITE, client=client).describe(
        in_cloud_session=in_cloud_session
    )

    assert BUILD_START_COMMAND in description


@pytest.mark.parametrize("in_cloud_session", [True, False])
def test_the_remedy_names_the_command_to_run_once_the_site_is_reached(
    in_cloud_session: bool,
):
    """
    The remedy ends with the command it was given, not always the build start.
    """
    access = SiteAccess(site=SITE, retry_command=ANOTHER_COMMAND)

    assert ANOTHER_COMMAND in access.remedy(in_cloud_session=in_cloud_session)


def test_the_retry_command_runs_this_module():
    """
    The retry command runs this module.
    """
    assert BUILD_START_COMMAND.endswith(f"-m {basstler.plan_site.build_start.__name__}")


# %% checking the access before any save


def test_a_session_that_can_read_the_site_repository_is_told_nothing():
    """
    A session that can read the site repository is told nothing.
    """
    assert (
        SiteAccess(site=SITE).missing_access(
            client=SiteAnsweringClient(), in_cloud_session=True
        )
        is None
    )


def test_a_cloud_session_that_cannot_read_the_site_repository_is_told_to_attach_it():
    """
    A cloud session that cannot read the site repository is told to attach it.
    """
    client = SiteAnsweringClient(refusal=HTTPStatus.FORBIDDEN)

    missing = SiteAccess(site=SITE).missing_access(client=client, in_cloud_session=True)

    assert missing.endswith(SiteAccess(site=SITE).remedy(in_cloud_session=True))


# %% after a maintenance pass


def test_the_plan_site_rebuild_is_installed_as_a_follow_up_to_closing():
    """
    The plan site rebuild is installed as a follow up to closing.
    """
    assert PlanSiteRebuild() in LandedClosingFollowUps.installed().follow_ups


# %% the runner each caller of the recorded site reads it through


def read_recorded_site_through(monkeypatch, tmp_path, *arguments) -> GitCommandRunner:
    """
    :return: The runner the recorded site's notes branch is read through.
    """
    runners: list[GitCommandRunner] = []
    monkeypatch.setenv(ClaudeCodeVariable.PROJECT_DIRECTORY, str(tmp_path))
    monkeypatch.setattr(
        SiteRepository,
        "recorded_on",
        classmethod(
            lambda cls, notes_branch: runners.append(notes_branch.repository.git)
        ),
    )

    recorded_site(*arguments)

    return runners[0]


def test_a_hook_reads_the_recorded_site_with_the_network_timeout(monkeypatch, tmp_path):
    """
    A hook reads the recorded site with the network timeout.
    """
    runner = read_recorded_site_through(monkeypatch, tmp_path)

    assert runner.silence_limit == NETWORK_TIMEOUT


def test_a_hook_the_session_waits_for_reads_the_recorded_site_with_a_total_limit(
    monkeypatch, tmp_path
):
    """
    However much the remote sends until then.
    """
    monkeypatch.setenv(GitBasstlerVariable.SESSION_WAITS, EnvironmentFlag.TRUE)

    runner = read_recorded_site_through(monkeypatch, tmp_path)

    assert runner.network_time_limit == NETWORK_TIMEOUT


def test_a_build_started_by_a_save_reads_the_recorded_site_without_a_limit(
    monkeypatch, tmp_path
):
    """
    A build started by a save reads the recorded site without a limit.
    """
    runner = read_recorded_site_through(monkeypatch, tmp_path, None)

    assert runner.silence_limit is None


def test_starting_the_recorded_build_reads_the_site_without_a_limit(monkeypatch):
    """
    Starting the recorded build reads the site without a limit.
    """
    asked: list[object] = []
    monkeypatch.setattr(
        basstler.plan_site.build_start,
        "recorded_site",
        lambda **keywords: asked.append(keywords),
    )

    start_recorded_build()

    assert asked == [{"silence_limit": None}]


# %% notes that cannot be read


@pytest.fixture
def unreachable_notes(fork_checkout, tmp_path, monkeypatch) -> None:
    """
    Run in a clone whose notes remote cannot be reached.
    """
    monkeypatch.setenv(
        ClaudeCodeVariable.PROJECT_DIRECTORY, fork_checkout.project_root.as_posix()
    )
    fork_checkout.run_git(
        "remote", "set-url", RemoteName.ORIGIN, (tmp_path / "unreachable").as_uri()
    )


@pytest.mark.parametrize("command", [start_build, check_access])
def test_a_command_does_not_say_there_is_no_plan_site_when_the_notes_are_unreachable(
    unreachable_notes, command: Callable[[], object]
):
    """
    Notes that cannot be read may record a plan site, so git's error is the answer.
    """
    with pytest.raises(GitCommandFailed):
        command()


def test_a_maintenance_pass_is_told_how_to_start_the_build_it_could_not(
    unreachable_notes,
):
    """
    The pass closed pull requests already, so its report names the command left to run
    instead of the pass failing.
    """
    assert BUILD_START_COMMAND in PlanSiteRebuild().respond_to_closing(closed=[])


def test_a_maintenance_pass_keeps_its_report_when_the_notes_stop_answering(
    notes_answering_once,
):
    """
    The notes are read once, so none of the reads of them ends the pass.
    """
    assert BUILD_START_COMMAND in PlanSiteRebuild().respond_to_closing(closed=[])


# %% a clone without a remote for its notes


def test_a_clone_without_a_notes_remote_starts_no_build(clone_without_origin, capsys):
    """
    It has no notes, so no plan site lists it.
    """
    status = start_build()

    assert (status, capsys.readouterr().out) == (
        BuildStartExitCode.SUCCESS,
        "No plan site lists this repository, so no build was started.\n",
    )


def test_a_clone_without_a_notes_remote_has_no_site_to_reach(
    clone_without_origin, capsys
):
    """
    It has no notes, so there is no site repository to give the session access to.
    """
    status = check_access()

    assert (status, capsys.readouterr().out) == (
        BuildStartExitCode.PLAN_SITE_UNRESOLVED,
        f"{NO_SITE_REPOSITORY}\n",
    )


def test_a_maintenance_pass_says_nothing_of_a_site_without_a_notes_remote(
    clone_without_origin,
):
    """
    No plan site lists the clone, so there is no build left to start.
    """
    assert PlanSiteRebuild().respond_to_closing(closed=[]) is None
