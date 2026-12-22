"""
Tests for :mod:`basstler.plan_site.session_start_steps`: a session start moving the local
site's service onto the release it runs.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest

import basstler.playbook.session_start
from basstler.environment import PythonVariable, UserDirectoryVariable
from basstler.github.release_version import ReleaseVersion
from basstler.locations import ClaudeCodeVariable, ProjectLocation
from basstler.package_map import Distribution
from basstler.plan_site import local_commands
from basstler.plan_site.contribution import HubContribution
from basstler.plan_site.local_commands import Desktop, LocalSiteCommand, ServeSettings
from basstler.plan_site.session_start_steps import LocalServiceUpdate
from basstler.plan_site.user_service import SystemctlWord, UserService
from basstler.playbook.contribution import PackageContribution
from basstler.playbook.session_start import StepReport, SummaryRow
from basstler.program_call import ProgramCall
from basstler.text_file import TextFile

from basstler_testing.constants.environment import ServiceControllerStubVariable
from basstler_testing.constants.paths import PlaybookSnippet
from basstler_testing.executable_stubs import NEEDS_SCRIPT_AS_EXECUTABLE
from basstler_testing.installed_release import write_installed_release

SESSION_RELEASE = ReleaseVersion(4, 8, 0)
"""
The release the session runs.
"""

OLDER_RELEASE = ReleaseVersion(4, 7, 0)
"""
The release the installed service serves.
"""


@pytest.fixture
def service_kind(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> type[UserService]:
    """
    :return: The kind of service of this computer, none of which is installed for a user
        whose directories are the test's own, in a session of :data:`SESSION_RELEASE`.
    """
    installed = tmp_path / "installed"
    write_installed_release(installed, Distribution.HUB, SESSION_RELEASE)
    monkeypatch.syspath_prepend(installed)
    monkeypatch.setenv(
        PythonVariable.IMPORT_PATH,
        os.pathsep.join(
            (str(installed), os.environ.get(PythonVariable.IMPORT_PATH, ""))
        ),
    )
    monkeypatch.setenv(
        UserDirectoryVariable.CONFIGURATION_HOME.variable, str(tmp_path / "config")
    )
    return Desktop.of_this_computer().service_kind


def write_service(kind: type[UserService], release: ReleaseVersion) -> None:
    """
    Install the service as far as its files go, without starting anything.

    :param kind: The kind of service.
    :param release: The release it serves.
    """
    kind.for_current_user(ServeSettings().service_command(), release).write_definition()


def printing(text: str, exit_code: int) -> ProgramCall:
    """
    :param text: What the command writes, to standard error where it fails.
    :param exit_code: What it exits with.
    :return: A command standing in for the one that moves the service.
    """
    stream = "stderr" if exit_code else "stdout"
    return ProgramCall(
        sys.executable,
        (
            "-c",
            f"import sys; print({text!r}, file=sys.{stream}); sys.exit({exit_code})",
        ),
    )


# %% the row


def test_says_when_the_local_sites_service_moved_onto_this_release(
    service_kind: type[UserService], tmp_path: Path
):
    """
    A service moved onto this release is said as the move says it.
    """
    write_service(service_kind, OLDER_RELEASE)
    moved = "moved the local site's service from 4.7.0 to 4.8.0"

    report = LocalServiceUpdate(printing(moved, 0)).run(tmp_path)

    assert report == StepReport(moved)


def test_says_how_to_move_the_local_sites_service_by_hand_when_it_fails(
    service_kind: type[UserService], tmp_path: Path
):
    """
    A move systemd refused names the error and the command that retries it.
    """
    write_service(service_kind, OLDER_RELEASE)
    failure = "systemd refused the restart"

    report = LocalServiceUpdate(printing(failure, 1)).run(tmp_path)

    assert report == StepReport(
        f"could not move the local site's service onto this release ({failure}) - run: "
        f'"${{BASSTLER_PYTHON}}" -m {local_commands.__name__} '
        f"{LocalSiteCommand.UPDATE_SERVICE}"
    )


def test_says_nothing_where_no_service_is_installed(
    service_kind: type[UserService], tmp_path: Path
):
    """
    Following the release never installs a service nobody asked for.
    """
    assert LocalServiceUpdate(printing("moved", 0)).run(tmp_path) is None


def test_says_nothing_of_a_service_already_on_this_release(
    service_kind: type[UserService], tmp_path: Path
):
    """
    A current service is left running.
    """
    write_service(service_kind, SESSION_RELEASE)

    assert LocalServiceUpdate(printing("moved", 0)).run(tmp_path) is None


# %% a move the session start does not wait for

CONTROLLER_SECONDS = 1.5
"""
How long each of the three calls of the service's controller takes.
"""


def start_session_moving_the_service(
    project_root: Path, deadline_seconds: float
) -> subprocess.Popen[str]:
    """
    :param project_root: The project, given a playbook that only moves the service.
    :param deadline_seconds: How long the session start waits for the move.
    :return: The started runner of the session-start steps, in a process group of its
        own.
    """
    TextFile(project_root / ProjectLocation.PLAYBOOK).write(
        TextFile(PlaybookSnippet.LOCAL_SERVICE_UPDATE / ProjectLocation.PLAYBOOK).read()
    )
    return subprocess.Popen(
        (
            sys.executable,
            "-m",
            basstler.playbook.session_start.__name__,
            "--deadline-seconds",
            str(deadline_seconds),
        ),
        stdout=subprocess.PIPE,
        encoding="utf-8",
        env={**os.environ, ClaudeCodeVariable.PROJECT_DIRECTORY: str(project_root)},
        start_new_session=True,
    )


def wait_until(condition: Callable[[], bool]) -> None:
    """
    :param condition: What to wait for, for at most 30 seconds.
    """
    give_up = time.monotonic() + 30
    while not condition() and time.monotonic() < give_up:
        time.sleep(0.05)


def assert_the_service_was_moved(kind: type[UserService], controller_log: Path) -> None:
    """
    Wait for the move to end, then check that it is whole.

    :param kind: The kind of service.
    :param controller_log: The calls the service's controller was given.
    """
    wait_until(lambda: kind.installed_for_current_user().release == SESSION_RELEASE)
    service = kind.installed_for_current_user()
    assert service.release == SESSION_RELEASE
    assert TextFile(controller_log).read().splitlines() == [
        " ".join(step.arguments) for step in service.starting_steps()
    ]


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_move_that_outlasts_the_deadline_still_ends(
    service_kind: type[UserService],
    systemctl_log: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    The session goes on at the deadline, and the service is started all the same.
    """
    write_service(service_kind, OLDER_RELEASE)
    monkeypatch.setenv(ServiceControllerStubVariable.SECONDS, str(CONTROLLER_SECONDS))

    session_start = start_session_moving_the_service(tmp_path, CONTROLLER_SECONDS)
    rows, _ = session_start.communicate()

    late = SummaryRow.from_lateness(
        LocalServiceUpdate.summary_label, CONTROLLER_SECONDS
    )
    assert rows == f"{late.rendered}\n"
    assert service_kind.installed_for_current_user().release != SESSION_RELEASE
    assert_the_service_was_moved(service_kind, systemctl_log)


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_move_survives_the_session_start_that_began_it(
    service_kind: type[UserService],
    systemctl_log: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    A session start killed with every process of its group leaves no service stopped.
    """
    write_service(service_kind, OLDER_RELEASE)
    monkeypatch.setenv(ServiceControllerStubVariable.SECONDS, str(CONTROLLER_SECONDS))

    session_start = start_session_moving_the_service(tmp_path, 30)
    wait_until(systemctl_log.exists)
    os.killpg(session_start.pid, signal.SIGKILL)

    assert session_start.wait() == -signal.SIGKILL
    assert SystemctlWord.RESTART not in TextFile(systemctl_log).read()
    assert_the_service_was_moved(service_kind, systemctl_log)


# %% the default playbook


def test_the_move_is_in_the_default_playbook():
    """
    Every session start without a playbook of its own keeps the service current.
    """
    assert HubContribution in PackageContribution.installed_package_contributions()
    assert LocalServiceUpdate() in HubContribution.playbook_components
