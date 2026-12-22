"""
Tests for :mod:`basstler.plan_site.session_start_steps`: a session start moving the local
site's service onto the release it runs.
"""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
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
from basstler.plan_site.local_server import LocalSiteServer
from basstler.plan_site.session_start_steps import LocalServiceUpdate
from basstler.plan_site.user_service import SystemctlWord, UserService
from basstler.playbook.contribution import PackageContribution
from basstler.playbook.session_start import Deadline, StepReport
from basstler.program_call import ProgramCall
from basstler.text_file import TextFile

from basstler_testing.constants.environment import ServiceControllerStubVariable
from basstler_testing.constants.paths import PlaybookSnippet
from basstler_testing.executable_stubs import NEEDS_SCRIPT_AS_EXECUTABLE
from basstler_testing.installed_release import write_installed_release

SESSION_RELEASE = ReleaseVersion(major=4, minor=8, patch=0)
"""
The release the session runs.
"""

OLDER_RELEASE = ReleaseVersion(major=4, minor=7, patch=0)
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
    return Desktop.from_this_computer().service_kind


def write_service(kind: type[UserService], release: ReleaseVersion) -> None:
    """
    Install the service as far as its files go, without starting anything.

    :param kind: The kind of service.
    :param release: The release it serves.
    """
    kind.from_current_user(
        command=ServeSettings().service_command(), release=release
    ).write_definition()


def printing(text: str, exit_code: int) -> ProgramCall:
    """
    :param text: What the command writes, to standard error where it fails.
    :param exit_code: What it exits with.
    :return: A command standing in for the one that moves the service.
    """
    stream = "stderr" if exit_code else "stdout"
    return ProgramCall(
        program=sys.executable,
        arguments=(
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

    report = LocalServiceUpdate(command=printing(moved, 0)).run(project_root=tmp_path)

    assert report == StepReport(line=moved)


def test_says_how_to_move_the_local_sites_service_by_hand_when_it_fails(
    service_kind: type[UserService], tmp_path: Path
):
    """
    A move systemd refused names the error and the command that retries it.
    """
    write_service(service_kind, OLDER_RELEASE)
    failure = "systemd refused the restart"

    report = LocalServiceUpdate(command=printing(failure, 1)).run(project_root=tmp_path)

    assert report == StepReport(
        line=f"could not move the local site's service onto this release ({failure}) - run: "
        f'"${{BASSTLER_PYTHON}}" -m {local_commands.__name__} '
        f"{LocalSiteCommand.UPDATE_SERVICE}"
    )


def test_says_nothing_where_no_service_is_installed(
    service_kind: type[UserService], tmp_path: Path
):
    """
    Following the release never installs a service nobody asked for.
    """
    assert (
        LocalServiceUpdate(command=printing("moved", 0)).run(project_root=tmp_path)
        is None
    )


def test_says_nothing_of_a_service_already_on_this_release(
    service_kind: type[UserService], tmp_path: Path
):
    """
    A current service is left running.
    """
    write_service(service_kind, SESSION_RELEASE)

    assert (
        LocalServiceUpdate(command=printing("moved", 0)).run(project_root=tmp_path)
        is None
    )


def test_says_nothing_where_another_session_finished_the_move_meanwhile(
    service_kind: type[UserService], tmp_path: Path
):
    """
    The command then finds nothing to move, and prints nothing.
    """
    write_service(service_kind, OLDER_RELEASE)

    assert (
        LocalServiceUpdate(command=printing("", 0)).run(project_root=tmp_path) is None
    )


# %% a move held on its way


@dataclass(frozen=True, kw_only=True)
class HeldMove:
    """
    A session start's move of the service, held at one call of the service's controller.
    """

    session_start: subprocess.Popen[str]
    """
    The runner of the session-start steps, in a process group of its own.
    """

    controller_log: Path
    """
    The calls the service's controller was given.
    """

    let_go: Path
    """
    The file whose existence lets the move go on.
    """

    @classmethod
    def begin(
        cls, *, project_root: Path, controller_log: Path, let_go: Path, held_call: str
    ) -> HeldMove:
        """
        Start a session that only moves the service, and wait until its move is held.

        :param project_root: The project the session works in.
        :param controller_log: The calls the service's controller is given.
        :param let_go: The file whose existence lets the move go on.
        :param held_call: The word of the call the move is held at.
        :return: The held move.
        """
        TextFile(path=project_root / ProjectLocation.PLAYBOOK).write(
            text=TextFile(
                path=PlaybookSnippet.LOCAL_SERVICE_UPDATE / ProjectLocation.PLAYBOOK
            ).read()
        )
        session_start = subprocess.Popen(
            (
                sys.executable,
                "-m",
                basstler.playbook.session_start.__name__,
                "--deadline-seconds",
                str(PATIENCE_SECONDS),
            ),
            stdout=subprocess.PIPE,
            encoding="utf-8",
            env={
                **os.environ,
                ClaudeCodeVariable.PROJECT_DIRECTORY: str(project_root),
                ServiceControllerStubVariable.HELD_CALL: held_call,
                ServiceControllerStubVariable.LET_GO: str(let_go),
            },
            start_new_session=True,
        )
        wait_until(
            lambda: (
                controller_log.exists() and held_call in calls_in(controller_log)[-1]
            )
        )
        return cls(
            session_start=session_start, controller_log=controller_log, let_go=let_go
        )

    def finish(self) -> list[str]:
        """
        Let the move go on, and wait for its last call.

        :return: Every call the service's controller was given.
        """
        self.let_go.touch()
        wait_until(lambda: SystemctlWord.RESTART in calls_in(self.controller_log)[-1])
        return calls_in(self.controller_log)


PATIENCE_SECONDS = 120
"""
How long a test waits for what is certain to happen, so a slow computer fails none.
"""


def wait_until(condition: Callable[[], bool]) -> None:
    """
    :param condition: What to wait for, for at most :data:`PATIENCE_SECONDS`.
    """
    give_up = time.monotonic() + PATIENCE_SECONDS
    while not condition():
        assert time.monotonic() < give_up
        time.sleep(0.05)


def calls_in(controller_log: Path) -> list[str]:
    """
    :param controller_log: The calls the service's controller was given.
    :return: Each call's arguments, at least one line.
    """
    return TextFile(path=controller_log).read().splitlines() or [""]


def starting_calls(kind: type[UserService]) -> list[str]:
    """
    :param kind: The kind of service.
    :return: The calls that start the installed service once.
    """
    steps = kind.installed_for_current_user().starting_steps()
    return [" ".join(step.arguments) for step in steps]


@pytest.fixture
def let_go(tmp_path: Path) -> Iterator[Path]:
    """
    :return: The file that lets held calls go on, written once the test is over at the
        latest.
    """
    file = tmp_path / "let-go"
    yield file
    file.touch()


# %% a move the session start does not wait for


@dataclass(frozen=True, kw_only=True)
class DeadlineOnceHeld(Deadline):
    """
    A deadline that passes when the service's controller is given its first call.
    """

    controller_log: Path
    """
    The calls the service's controller was given.
    """

    def wait_for(self, *answers: Future) -> None:
        """
        :meth:`Deadline.wait_for`, until the first call.
        """
        wait_until(self.controller_log.exists)


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_move_that_outlasts_the_deadline_still_ends(
    service_kind: type[UserService],
    systemctl_log: Path,
    let_go: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    The session goes on at the deadline, and the service is started all the same.
    """
    write_service(service_kind, OLDER_RELEASE)
    monkeypatch.setenv(ServiceControllerStubVariable.HELD_CALL, SystemctlWord.USER)
    monkeypatch.setenv(ServiceControllerStubVariable.LET_GO, str(let_go))

    with ThreadPoolExecutor() as executor:
        answer = LocalServiceUpdate().answer_by(
            deadline=DeadlineOnceHeld(end=0.0, controller_log=systemctl_log),
            executor=executor,
            project_root=tmp_path,
        )
        answered_by_the_deadline = answer.done()
        let_go.touch()

    assert not answered_by_the_deadline
    assert answer.exception() is None
    assert service_kind.installed_for_current_user().release == SESSION_RELEASE
    assert calls_in(systemctl_log) == starting_calls(service_kind)


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_move_survives_the_session_start_that_began_it(
    service_kind: type[UserService], systemctl_log: Path, let_go: Path, tmp_path: Path
):
    """
    A session start killed with every process of its group leaves no service stopped.
    """
    write_service(service_kind, OLDER_RELEASE)
    move = HeldMove.begin(
        project_root=tmp_path,
        controller_log=systemctl_log,
        let_go=let_go,
        held_call=SystemctlWord.DAEMON_RELOAD,
    )

    os.killpg(move.session_start.pid, signal.SIGKILL)

    assert move.session_start.wait() == -signal.SIGKILL
    assert move.finish() == starting_calls(service_kind)
    assert service_kind.installed_for_current_user().release == SESSION_RELEASE


# %% a session that starts while another one moves the service


@NEEDS_SCRIPT_AS_EXECUTABLE
@pytest.mark.parametrize(
    "later_session_release",
    [ReleaseVersion(major=4, minor=7, patch=5), SESSION_RELEASE],
    ids=["older-release", "same-release"],
)
def test_a_session_starting_during_a_move_leaves_the_service_to_it(
    service_kind: type[UserService],
    systemctl_log: Path,
    let_go: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    later_session_release: ReleaseVersion,
):
    """
    A second move would restart the service twice, or end on the older release.
    """
    write_service(service_kind, OLDER_RELEASE)
    move = HeldMove.begin(
        project_root=tmp_path,
        controller_log=systemctl_log,
        let_go=let_go,
        held_call=SystemctlWord.DAEMON_RELOAD,
    )
    monkeypatch.setattr(
        ReleaseVersion, "installed", lambda distribution: later_session_release
    )

    report = LocalServiceUpdate(command=printing("moved again", 0)).run(
        project_root=tmp_path
    )

    assert report is None
    assert move.finish() == starting_calls(service_kind)
    assert service_kind.installed_for_current_user().release == SESSION_RELEASE


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_session_starting_while_the_old_server_stops_does_not_find_its_port_taken(
    service_kind: type[UserService],
    systemctl_log: Path,
    let_go: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    The server on the port is the user's own site, which the first move is replacing.
    """
    with socket.socket() as old_server:
        old_server.bind((LocalSiteServer.loopback_address, 0))
        service_kind.from_current_user(
            command=ServeSettings(port=old_server.getsockname()[1]).service_command(),
            release=OLDER_RELEASE,
        ).write_definition()
        move = HeldMove.begin(
            project_root=tmp_path,
            controller_log=systemctl_log,
            let_go=let_go,
            held_call=SystemctlWord.RESTART,
        )
        old_server.listen()
        # The controller no longer calls the stopping service active.
        monkeypatch.setenv(ServiceControllerStubVariable.EXIT_CODE, "3")

        report = LocalServiceUpdate().run(project_root=tmp_path)

    assert report is None
    assert move.finish() == starting_calls(service_kind)


# %% the default playbook


def test_the_move_is_in_the_default_playbook():
    """
    Every session start without a playbook of its own keeps the service current.
    """
    assert HubContribution in PackageContribution.installed_package_contributions()
    assert LocalServiceUpdate() in HubContribution.playbook_components
