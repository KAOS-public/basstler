"""
Tests for :mod:`basstler.upstream_reviews.session_start_steps`: a session start keeping
the fork's Action at the release the session runs.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

from basstler.git.commands import GitCommandFailed
from basstler.locations import BasstlerVariable
from basstler.playbook.contribution import PackageContribution
from basstler.shell_configuration import (
    PersonalNotesSetting,
    ShellConfigurationFunction,
)
from basstler.playbook.playbook import Playbook
from basstler.playbook.session_start import SessionStart, StepReport, SummaryRow
from basstler.upstream_reviews.action.branch import (
    ActionBranch,
    ActionInstallation,
    InstallationState,
)
from basstler.upstream_reviews.contribution import ReviewsContribution
from basstler.upstream_reviews.session_start_steps import (
    ActionLine,
    UpstreamReviewsActionUpdate,
)
from basstler_testing.constants.paths import DatasetLocation, RepositoryLocation

from .test_action import Fork, git

OTHER_RELEASE = "v0.0.1"
"""
A release the session does not run.
"""


@pytest.fixture(autouse=True)
def notes_on_origin(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Keep a notes remote of whoever runs the tests from standing in for the fork's.
    """
    monkeypatch.delenv(PersonalNotesSetting.REMOTE.environment_variable, raising=False)


@pytest.fixture
def session_installation(fork: Fork) -> ActionInstallation:
    """
    :return: The Action as the release this session runs writes it.
    """
    named = ShellConfigurationFunction.BASSTLER_BRANCH_OR_TAG.run(fork.clone)
    return ActionInstallation(branch_or_tag=named.stdout.strip())


# %% the Action on the fork


def test_brings_an_action_at_another_release_to_the_session_s_release(
    fork: Fork, session_installation: ActionInstallation
):
    """
    Every release would otherwise leave the fork's Action stale until somebody ran the
    setup step again.
    """
    ActionInstallation(branch_or_tag=OTHER_RELEASE).install(branch=fork.branch)
    release = session_installation.branch_or_tag

    report = UpstreamReviewsActionUpdate().run(project_root=fork.clone)

    assert session_installation.state(branch=fork.branch) == (
        InstallationState.CURRENT,
        release,
    )
    assert report == StepReport(
        line=ActionLine.UPDATED.format(previous_release=OTHER_RELEASE, release=release)
    )


def test_installs_no_action_on_a_fork_that_has_none(
    fork: Fork, session_installation: ActionInstallation
):
    """
    Installing the Action is setup's decision; a session start only keeps one current.
    """
    report = UpstreamReviewsActionUpdate().run(project_root=fork.clone)

    assert session_installation.state(branch=fork.branch) == (
        InstallationState.MISSING,
        None,
    )
    assert report == StepReport(line=ActionLine.NOT_INSTALLED)


def test_pushes_nothing_where_the_action_is_current(
    fork: Fork, session_installation: ActionInstallation
):
    """
    An Action already at the session's release is left as it is.
    """
    session_installation.install(branch=fork.branch)
    installed = git(fork.remote, "rev-parse", ActionBranch.NAME)

    report = UpstreamReviewsActionUpdate().run(project_root=fork.clone)

    assert git(fork.remote, "rev-parse", ActionBranch.NAME) == installed
    assert report == StepReport(
        line=ActionLine.CURRENT.format(release=session_installation.branch_or_tag)
    )


# %% what stops it


def test_says_how_to_update_an_action_the_fork_refuses_to_change(
    fork: Fork, session_installation: ActionInstallation
):
    """
    The Action stays at its release, and the row names the command to run by hand.
    """
    ActionInstallation(branch_or_tag=OTHER_RELEASE).install(branch=fork.branch)
    installed = git(fork.remote, "rev-parse", ActionBranch.NAME)
    shutil.copy(
        DatasetLocation.MESSAGE_REFUSING_HOOK, fork.remote / "hooks" / "pre-receive"
    )
    release = session_installation.branch_or_tag

    report = UpstreamReviewsActionUpdate().run(project_root=fork.clone)

    assert git(fork.remote, "rev-parse", ActionBranch.NAME) == installed
    assert report == StepReport(
        line=ActionLine.UPDATE_REFUSED.format(
            previous_release=OTHER_RELEASE,
            release=release,
            interpreter=sys.executable,
            install_command=ActionBranch.install_module_options(branch_or_tag=release),
        )
    )


def test_a_fork_that_cannot_be_read_is_not_reported_as_having_no_action(fork: Fork):
    """
    The Action may well be there, so the row names what failed instead.
    """
    ActionInstallation(branch_or_tag=OTHER_RELEASE).install(branch=fork.branch)
    git(
        fork.clone,
        "remote",
        "set-url",
        "origin",
        (fork.remote.parent / "gone").as_uri(),
    )
    step = UpstreamReviewsActionUpdate()

    (row,) = SessionStart(playbook=Playbook(components=(step,))).run(
        project_root=fork.clone, deadline_seconds=20.0
    )

    with pytest.raises(GitCommandFailed) as unread:
        fork.branch.read_tip()
    assert row == SummaryRow.from_failure(
        summary_label=step.summary_label, error=unread.value
    )


def test_checks_nothing_for_a_plugin_naming_no_release(
    fork: Fork, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    A plugin outside a checkout whose manifest names no version runs no release.
    """
    plugin = tmp_path / "plugin"
    shutil.copytree(RepositoryLocation.HOOKS, plugin / "hooks")
    monkeypatch.setenv(BasstlerVariable.PLUGIN_ROOT, str(plugin))

    assert UpstreamReviewsActionUpdate().run(project_root=fork.clone) == StepReport(
        line=ActionLine.RELEASE_NOT_NAMED
    )


# %% the default playbook


def test_the_update_is_in_the_default_playbook():
    """
    Every session start without a playbook of its own keeps the Action current.
    """
    assert ReviewsContribution in PackageContribution.installed_package_contributions()
    assert UpstreamReviewsActionUpdate() in ReviewsContribution.playbook_components
