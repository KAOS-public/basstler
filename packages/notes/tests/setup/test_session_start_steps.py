"""
Tests for :mod:`basstler.setup.session_start_steps`: a session start saying whether the
plugin updates itself, and what is left to set up.
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from basstler.git.commands import GitCommandRunner
from basstler.git_vocabulary.configuration import GitConfigurationKey
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.github.release_version import ReleaseVersion
from basstler.locations import BasstlerVariable, ClaudeCodeVariable
from basstler.package_map import Distribution
from basstler.personal_notes.contribution import NotesContribution
from basstler.playbook.contribution import PackageContribution
from basstler.playbook.playbook import Playbook
from basstler.playbook.session_start import (
    SessionStart,
    SessionStartPhase,
    StepReport,
    SummaryRow,
)
from basstler.setup.environment import SetupBasstlerVariable
from basstler.setup.inspection import SetupFinding, SetupInspection
from basstler.setup.plugin_updates import (
    PluginInstallation,
    PluginSource,
    SessionPluginRecord,
)
from basstler.setup.report import CheckResult, CheckStatus, SetupCheckName
from basstler.setup.session_start_steps import PluginUpdatesReport, SetupVerdict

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
    releases.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
    releases.run(
        GitSubcommand.CONFIGURATION, GitConfigurationKey.USER_NAME, "Test Author"
    )
    releases.run(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.USER_EMAIL,
        "author@example.com",
    )
    releases.run(
        GitSubcommand.COMMIT,
        GitOption.QUIET,
        GitOption.ALLOW_EMPTY,
        GitOption.MESSAGE,
        "Release",
    )
    releases.run(GitSubcommand.TAG, RUNNING.tag)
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
    GitCommandRunner(working_directory=tmp_path / "published").run(
        GitSubcommand.TAG, NEWER.tag
    )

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


# %% the setup verdict


@pytest.mark.parametrize(
    ("status", "is_listed"),
    [
        (CheckStatus.OK, False),
        (CheckStatus.NEEDS_SETUP, True),
        (CheckStatus.IN_PROGRESS, False),
        (CheckStatus.UNVERIFIED, True),
        (CheckStatus.MISMATCHED, True),
        (CheckStatus.INFORMATIONAL, False),
    ],
)
def test_the_verdict_lists_what_is_left_to_the_user(
    status: CheckStatus,
    is_listed: bool,
    tmp_path: Path,
    plugin_root: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    Context, and what another process is setting up, leave the setup as it should be.
    """
    finding = SetupFinding(
        subject=SetupCheckName.PLAN_SITE,
        result=CheckResult(status=status, detail="why"),
    )
    monkeypatch.setattr(SetupInspection, "findings", lambda self: (finding,))

    report = SetupVerdict().run(project_root=tmp_path)

    assert report == (
        StepReport(
            line="1 check(s) need setup or could not be verified - run "
            "/setup-personal-notes:",
            details=(finding.summary_line,),
        )
        if is_listed
        else StepReport(line="ok")
    )


def test_a_finding_quoting_a_service_does_not_break_the_verdict_s_layout(
    tmp_path: Path, plugin_root: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    What a service answered may hold characters that do not print.
    """
    finding = SetupFinding(
        subject=SetupCheckName.PLAN_SITE,
        result=CheckResult(status=CheckStatus.UNVERIFIED, detail="\x1b[31mrefused"),
    )
    monkeypatch.setattr(SetupInspection, "findings", lambda self: (finding,))

    report = SetupVerdict().run(project_root=tmp_path)

    assert report.details == (StepReport.printable(text=finding.summary_line),)


@pytest.fixture
def inspected(monkeypatch: pytest.MonkeyPatch) -> list[SetupInspection]:
    """
    :return: The inspections asked for their findings, each of which finds nothing.
    """
    inspected: list[SetupInspection] = []

    def find_nothing(inspection: SetupInspection) -> tuple[SetupFinding, ...]:
        """
        :param inspection: The inspection asked, which is noted.
        :return: No finding.
        """
        inspected.append(inspection)
        return ()

    monkeypatch.setattr(SetupInspection, "findings", find_nothing)
    return inspected


def test_the_verdict_takes_the_notes_as_the_session_start_fetched_them(
    tmp_path: Path, plugin_root: Path, inspected: list[SetupInspection]
):
    """
    No remote is asked for them a second time.
    """
    SetupVerdict().run(project_root=tmp_path)

    (inspection,) = inspected
    assert inspection.clone.has_fetched_notes


def test_the_verdict_s_checks_have_a_time_limit(
    tmp_path: Path, plugin_root: Path, inspected: list[SetupInspection]
):
    """
    The session waits for them, unlike for the ones somebody runs themselves.
    """
    SetupVerdict(time_limit_seconds=3.0).run(project_root=tmp_path)

    (inspection,) = inspected
    assert inspection.time_limit_seconds == 3.0


def test_the_verdict_is_waited_for_past_the_deadline(
    tmp_path: Path, plugin_root: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    A slow network costs the session start time, never the findings.
    """

    def find_slowly(inspection: SetupInspection) -> tuple[SetupFinding, ...]:
        """
        :param inspection: The inspection asked.
        :return: No finding, well after the deadline.
        """
        time.sleep(0.2)
        return ()

    monkeypatch.setattr(SetupInspection, "findings", find_slowly)

    rows = SessionStart(playbook=Playbook(components=(SetupVerdict(),))).run(
        project_root=tmp_path, deadline_seconds=0.05
    )

    assert rows == (SummaryRow(summary_label=SetupVerdict.summary_label, line="ok"),)


def test_the_verdict_is_a_check_in_the_default_playbook():
    """
    The verdict runs beside the other checks, once every step that writes is done.
    """
    assert SetupVerdict() in NotesContribution.playbook_components
    assert SetupVerdict.phase is SessionStartPhase.CHECK
