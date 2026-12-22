"""
Tests for :mod:`basstler.setup.session_start_steps`: a session start saying whether the
plugin updates itself.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.git.commands import GitCommandRunner
from basstler.github.release_version import ReleaseVersion
from basstler.locations import BasstlerVariable, ClaudeCodeVariable
from basstler.package_map import Distribution
from basstler.personal_notes.contribution import NotesContribution
from basstler.playbook.contribution import PackageContribution
from basstler.playbook.session_start import StepReport
from basstler.setup.environment import SetupBasstlerVariable
from basstler.setup.plugin_updates import (
    PluginInstallation,
    PluginSource,
    SessionPluginRecord,
)
from basstler.setup.session_start_steps import PluginUpdatesReport

RUNNING = ReleaseVersion(major=1, minor=0, patch=0)
"""
The release the session runs.
"""

NEWER = ReleaseVersion(major=1, minor=1, patch=0)
"""
A release published after it.
"""


@pytest.fixture
def plugin_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """
    :return: A plugin run from a directory nothing updates, whose releases are those of
        a repository of the test's own.
    """
    directory = tmp_path / "plugin"
    directory.mkdir()
    published = tmp_path / "published"
    published.mkdir()
    releases = GitCommandRunner(working_directory=published)
    releases.run("init", "--quiet")
    releases.run("config", "user.name", "Test Author")
    releases.run("config", "user.email", "author@example.com")
    releases.run("commit", "--quiet", "--allow-empty", "-m", "Release")
    releases.run("tag", RUNNING.tag)
    monkeypatch.delenv(ClaudeCodeVariable.REMOTE, raising=False)
    monkeypatch.setenv(BasstlerVariable.PLUGIN_ROOT, str(directory))
    monkeypatch.setenv(SetupBasstlerVariable.HOME, str(tmp_path / "home"))
    monkeypatch.setenv(SetupBasstlerVariable.REPOSITORY_URL, published.as_uri())
    monkeypatch.setattr(
        ReleaseVersion, "installed", lambda distribution=Distribution.NOTES: RUNNING
    )
    return directory


def row_naming(
    plugin_root: Path, project_root: Path, latest: ReleaseVersion | None
) -> StepReport:
    """
    :param plugin_root: The running plugin.
    :param project_root: The project the session runs in.
    :param latest: The latest release the row is to know of.
    :return: The row of that plugin.
    """
    installation = PluginInstallation.from_session(
        plugin_root=plugin_root, project_root=project_root
    )
    return StepReport(
        line=installation.update_status(running=RUNNING, latest=latest).detail
    )


# %% the row


def test_says_whether_the_plugin_updates_itself(plugin_root: Path, tmp_path: Path):
    """
    A plugin run from a directory is said to be updated by nothing.
    """
    report = PluginUpdatesReport().run(project_root=tmp_path)

    assert report.line.startswith(f"it runs from {plugin_root},")
    assert report == row_naming(plugin_root, tmp_path, RUNNING)


def test_names_a_newer_release_of_the_configured_repository(
    plugin_root: Path, tmp_path: Path
):
    """
    The repository the plugin is installed from is the one asked for its releases.
    """
    GitCommandRunner(working_directory=tmp_path / "published").run("tag", NEWER.tag)

    report = PluginUpdatesReport().run(project_root=tmp_path)

    assert str(NEWER) in report.line
    assert report == row_naming(plugin_root, tmp_path, NEWER)


def test_releases_that_cannot_be_read_leave_the_row_without_one(
    plugin_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    Whether the plugin updates itself is known without the network.
    """
    monkeypatch.setenv(
        SetupBasstlerVariable.REPOSITORY_URL, (tmp_path / "gone").as_uri()
    )

    report = PluginUpdatesReport().run(project_root=tmp_path)

    assert report == row_naming(plugin_root, tmp_path, None)


# %% the record


def test_keeps_the_plugin_for_what_runs_without_a_session(
    plugin_root: Path, tmp_path: Path
):
    """
    The local site reads the running plugin's release and source from the record.
    """
    PluginUpdatesReport().run(project_root=tmp_path)

    assert SessionPluginRecord.read(
        path=SessionPluginRecord.path_for_current_user()
    ) == SessionPluginRecord(source=PluginSource.DIRECTORY, release=RUNNING)


# %% the default playbook


def test_the_report_is_in_the_default_playbook():
    """
    Every session start without a playbook of its own reports it.
    """
    assert NotesContribution in PackageContribution.installed_package_contributions()
    assert PluginUpdatesReport() in NotesContribution.playbook_components
