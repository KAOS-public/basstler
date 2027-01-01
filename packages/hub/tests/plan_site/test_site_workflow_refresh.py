"""
Tests for :mod:`basstler.plan_site.site_workflow_refresh`: the command that brings an
out of date site workflow up to date.
"""

from __future__ import annotations

import importlib.metadata
from pathlib import Path

import pytest

from basstler.environment import UvVariable
from basstler.exit_codes import StackExitCode
from basstler.github.release_version import (
    InstalledBuild,
    PublishedReleases,
    ReleaseVersion,
)
from basstler.github.repository import Repository
from basstler.locations import BasstlerVariable, ClaudeCodeVariable
from basstler.plan_site import site_workflow_refresh
from basstler.plan_site.site_repository import SiteRepository
from basstler.plan_site.site_workflow_refresh import (
    SiteWorkflowRefresh,
    refresh_site_workflow,
)
from basstler.shell_configuration import ShellConfigurationFunction

from basstler_testing.fork_checkout import ForkCheckout

ANY_RECORDED_SITE = SiteRepository(
    repository=Repository(owner="an-owner", name="a-site")
)
"""
A plan site this clone's notes record.
"""


def refuse_to_clone(*arguments: object) -> None:
    """
    Fail the test: the command went on to compare workflows.
    """
    pytest.fail("an older release must not go on to write a workflow")


# %% a repository no plan site lists


def test_a_repository_no_plan_site_lists_is_left_alone(
    fork_checkout: ForkCheckout,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """
    Without a recorded site there is no site workflow to bring up to date.
    """
    monkeypatch.chdir(fork_checkout.project_root)
    monkeypatch.delenv(ClaudeCodeVariable.PROJECT_DIRECTORY, raising=False)

    exit_code = refresh_site_workflow()

    assert (exit_code, capsys.readouterr().out) == (StackExitCode.SUCCESS, "")


def test_a_clone_without_a_notes_remote_is_left_alone(
    clone_without_origin: ForkCheckout, capsys: pytest.CaptureFixture[str]
):
    """
    It has no notes, so no plan site lists it.
    """
    exit_code = refresh_site_workflow()

    assert (exit_code, capsys.readouterr().out) == (StackExitCode.SUCCESS, "")


# %% a source build older than the latest release


def test_an_older_source_build_writes_nothing_and_says_why(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    """
    A build between two releases is no release itself, and would revert the workflow of
    the later one all the same.

    The checkout may be current and only installed long ago.
    """
    build = InstalledBuild(version="1.0.1.dev2+gabc123")
    latest = ReleaseVersion(major=1, minor=0, patch=1)
    monkeypatch.setattr(
        site_workflow_refresh, "recorded_site", lambda: ANY_RECORDED_SITE
    )
    monkeypatch.setattr(
        importlib.metadata, "version", lambda distribution: build.version
    )
    monkeypatch.setattr(PublishedReleases, "latest", lambda self: latest)
    monkeypatch.setattr(site_workflow_refresh, "clone_publication", refuse_to_clone)

    exit_code = refresh_site_workflow()

    said = SiteWorkflowRefresh(site=ANY_RECORDED_SITE).describe_left_alone(
        build=build, release=latest
    )
    assert (exit_code, capsys.readouterr().out) == (StackExitCode.SUCCESS, f"{said}\n")


def test_an_older_source_build_is_told_to_reinstall_where_the_session_runs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """
    A plain ``uv sync`` updates the checkout's own environment, so the session would say
    the same at every start.
    """
    environment_directory = (tmp_path / "environment").as_posix()
    monkeypatch.setenv(BasstlerVariable.ENVIRONMENT_DIRECTORY, environment_directory)
    install = ShellConfigurationFunction.PRINT_BASSTLER_INSTALL_COMMAND.run()

    said = SiteWorkflowRefresh(site=ANY_RECORDED_SITE).describe_left_alone(
        build=InstalledBuild(version="1.0.1.dev2+gabc123"),
        release=ReleaseVersion(major=1, minor=0, patch=1),
    )

    assert said.endswith(
        f"reinstall it: {install.stdout.strip()} --reinstall-package basstler"
    )
    assert f"{UvVariable.PROJECT_ENVIRONMENT}={environment_directory} " in said


@pytest.mark.parametrize("version", ["1.1.0rc1", "1.0.1+local"])
def test_a_build_that_names_no_release_is_not_called_older(version: str):
    """
    It may well be newer, and reinstalling it would change nothing.
    """
    release = ReleaseVersion(major=1, minor=0, patch=1)

    said = SiteWorkflowRefresh(site=ANY_RECORDED_SITE).describe_left_alone(
        build=InstalledBuild(version=version), release=release
    )

    assert said == (
        f"the site workflow on {ANY_RECORDED_SITE.repository.full_name} was left as it "
        f"is: this build of basstler, {version}, cannot be told to be newer than the "
        f"published {release.tag}"
    )


# %% an older release than the latest


def test_an_older_release_writes_nothing_so_it_cannot_revert_a_newer_one(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    """
    A session running a release behind the latest would write the older workflow over
    the newer release's, which the next session reverts in turn.
    """
    monkeypatch.setattr(
        site_workflow_refresh, "recorded_site", lambda: ANY_RECORDED_SITE
    )
    monkeypatch.setattr(
        ReleaseVersion, "installed", lambda: ReleaseVersion(major=1, minor=0, patch=0)
    )
    monkeypatch.setattr(
        PublishedReleases,
        "latest",
        lambda self: ReleaseVersion(major=1, minor=0, patch=1),
    )
    monkeypatch.setattr(site_workflow_refresh, "clone_publication", refuse_to_clone)

    exit_code = refresh_site_workflow()

    assert (exit_code, capsys.readouterr().out) == (StackExitCode.SUCCESS, "")
