"""
Tests for updating the locally served plan site to a newer release from its page.
"""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from pathlib import Path

import pytest

from basstler.github.release_version import ReleaseVersion
from basstler.package_map import Distribution
from basstler.plan_site import detached_start
from basstler.plan_site.locations import BasstlerHomeLocation
from basstler.plan_site.logon_task import LogonTaskService, WindowsAccount
from basstler.plan_site.release_update import (
    ReleaseInstaller,
    ReleaseUpdate,
    ServiceEnvironment,
    UpdateState,
    UvWord,
)
from basstler.plan_site.user_service import SystemdRunWord, SystemdUserService
from basstler.program_call import ProgramCall
from basstler.setup.environment import SetupBasstlerVariable

# %% the installer

NEWER_RELEASE = ReleaseVersion(major=6, minor=7, patch=0)
"""
The release the tests update to.
"""

MOVE_ARGUMENTS = ("-m", "basstler.plan_site.local_commands", "update-service")
"""
What the tests' installers start the environment's interpreter with to move the service.
"""


def running_service(tmp_path: Path) -> SystemdUserService:
    """
    :return: A service whose command runs this test's interpreter.
    """
    return SystemdUserService(
        command=ProgramCall(
            program=sys.executable,
            arguments=("-m", "basstler.plan_site.local_commands"),
        ),
        unit_directory=tmp_path / "units",
        search_path="/usr/bin",
    )


@pytest.fixture
def installer(tmp_path: Path) -> ReleaseInstaller:
    """
    An installer of the service this test's interpreter runs, with a ``uv`` of its own.
    """
    return ReleaseInstaller(
        service=running_service(tmp_path),
        uv=tmp_path / "uv",
        environment=ServiceEnvironment(directory=tmp_path / "plan-site"),
        move_arguments=MOVE_ARGUMENTS,
    )


def test_installing_makes_the_environment_then_installs_the_release_into_it(
    installer: ReleaseInstaller,
):
    """
    The environment is made from this interpreter where it is missing, and the release
    of the meta package is installed into it.
    """
    making, installing = installer.installing_steps(release=NEWER_RELEASE)

    assert making.words == (
        str(installer.uv),
        UvWord.VIRTUAL_ENVIRONMENT,
        UvWord.ALLOW_EXISTING,
        UvWord.PYTHON,
        sys.executable,
        str(installer.environment.directory),
    )
    assert installing.words == (
        str(installer.uv),
        UvWord.PIP,
        UvWord.INSTALL,
        UvWord.PYTHON,
        str(installer.environment.interpreter),
        f"{Distribution.META_PACKAGE}=={NEWER_RELEASE}",
    )


def test_the_service_is_moved_last_by_a_call_that_outlives_it(
    installer: ReleaseInstaller,
):
    """
    After installing, the environment's interpreter moves the service, started so that
    the restart it causes does not end it.
    """
    *_, moving = installer.steps(release=NEWER_RELEASE)

    assert moving == installer.service.call_outliving_service(
        command=ProgramCall(
            program=str(installer.environment.interpreter), arguments=MOVE_ARGUMENTS
        )
    )


def test_a_systemd_service_starts_the_call_as_a_unit_of_its_own(tmp_path: Path):
    """
    ``systemd-run`` starts the call outside the service's unit, which a restart ends.
    """
    command = ProgramCall(program="/env/python", arguments=MOVE_ARGUMENTS)

    outliving = running_service(tmp_path).call_outliving_service(command=command)

    assert outliving.words == (
        SystemdRunWord.PROGRAM,
        "--user",
        SystemdRunWord.COLLECT,
        SystemdRunWord.QUIET,
        *command.words,
    )


def test_a_logon_task_starts_the_call_through_a_process_that_ends_at_once(
    tmp_path: Path,
):
    """
    On Windows the call is started by :mod:`~basstler.plan_site.detached_start`, so
    ending the task's process tree misses it.
    """
    service = LogonTaskService(
        command=ProgramCall(program="C:/site/python.exe"),
        directory=tmp_path,
        account=WindowsAccount(login="someone", domain="COMPUTER"),
    )
    command = ProgramCall(program="C:/env/python.exe", arguments=MOVE_ARGUMENTS)

    outliving = service.call_outliving_service(command=command)

    assert outliving.words == (
        command.program,
        "-m",
        detached_start.__name__,
        *command.words,
    )


# %% which process may update itself


def test_a_process_that_is_no_installed_service_cannot_update_itself():
    """
    With no service installed, there is nothing to move onto a newer release.
    """
    assert (
        ReleaseInstaller.from_running_service(
            service=None, move_arguments=MOVE_ARGUMENTS
        )
        is None
    )


def test_a_process_other_than_the_installed_service_cannot_update_it(tmp_path: Path):
    """
    A ``serve`` started by hand leaves the installed service, run by another
    interpreter, alone.
    """
    service = SystemdUserService(
        command=ProgramCall(program=str(tmp_path / "other" / "python")),
        unit_directory=tmp_path,
        search_path="",
    )

    assert (
        ReleaseInstaller.from_running_service(
            service=service, move_arguments=MOVE_ARGUMENTS
        )
        is None
    )


def test_the_service_cannot_update_itself_without_a_uv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    Where no ``uv`` is on ``PATH`` or in basstler's home, nothing can install a release.
    """
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    environment = {SetupBasstlerVariable.HOME: str(tmp_path / "home")}

    installer = ReleaseInstaller.from_running_service(
        service=running_service(tmp_path),
        move_arguments=MOVE_ARGUMENTS,
        environment=environment,
    )

    assert installer is None


def test_the_service_installs_with_the_uv_basstler_installed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    Without a ``uv`` on ``PATH``, the one basstler installed in its home is used, and
    the release goes into the service's environment there.
    """
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    home = tmp_path / "home"
    programs = home / BasstlerHomeLocation.INSTALLED_UV
    programs.mkdir(parents=True)
    uv = programs / ("uv.exe" if sys.platform == "win32" else "uv")
    uv.touch(mode=0o755)
    environment = {SetupBasstlerVariable.HOME: str(home)}

    installer = ReleaseInstaller.from_running_service(
        service=running_service(tmp_path),
        move_arguments=MOVE_ARGUMENTS,
        environment=environment,
    )

    assert installer == ReleaseInstaller(
        service=running_service(tmp_path),
        uv=uv,
        environment=ServiceEnvironment(
            directory=home / BasstlerHomeLocation.SERVICE_ENVIRONMENT
        ),
        move_arguments=MOVE_ARGUMENTS,
    )


# %% the update's progress


@dataclass(frozen=True, kw_only=True)
class InstallerOfPythonCalls(ReleaseInstaller):
    """
    An installer whose steps are Python one-liners ending with the given exit codes,
    each leaving a file behind once it ran.
    """

    exit_codes: tuple[int, ...] = ()
    """
    The exit code of each step, in order.
    """

    def steps(self, *, release: ReleaseVersion) -> tuple[ProgramCall, ...]:
        return tuple(
            ProgramCall(
                program=sys.executable,
                arguments=(
                    "-c",
                    "import pathlib, sys; "
                    f"pathlib.Path(sys.argv[1]).touch(); "
                    f"sys.stderr.write('step {number} said so'); "
                    f"sys.exit({exit_code})",
                    str(self.ran_marker(number)),
                ),
            )
            for number, exit_code in enumerate(self.exit_codes)
        )

    def ran_marker(self, number: int) -> Path:
        """
        :return: The file step *number* leaves once it ran.
        """
        return self.environment.directory.parent / f"step-{number}-ran"


def python_call_update(tmp_path: Path, *exit_codes: int) -> ReleaseUpdate:
    """
    :return: An update whose steps end with *exit_codes*, run at once when started.
    """
    return ReleaseUpdate(
        installer=InstallerOfPythonCalls(
            service=running_service(tmp_path),
            uv=tmp_path / "uv",
            environment=ServiceEnvironment(directory=tmp_path / "plan-site"),
            move_arguments=MOVE_ARGUMENTS,
            exit_codes=exit_codes,
        ),
        start_installing=lambda update: update(),
    )


def test_an_update_whose_every_step_succeeds_restarts_the_service(tmp_path: Path):
    """
    Once every step ran, the service restarts on the release.
    """
    update = python_call_update(tmp_path, 0, 0, 0)

    update.start(release=NEWER_RELEASE)

    assert (update.state, update.release, update.failure) == (
        UpdateState.RESTARTING,
        NEWER_RELEASE,
        None,
    )


def test_a_failing_step_stops_the_update_with_what_it_said(tmp_path: Path):
    """
    The first step that fails ends the update, saying why, and no later step runs.
    """
    update = python_call_update(tmp_path, 0, 1, 0)

    update.start(release=NEWER_RELEASE)

    assert (update.state, update.failure) == (UpdateState.FAILED, "step 1 said so")
    assert not update.installer.ran_marker(2).exists()


def test_an_update_already_running_is_not_started_again(tmp_path: Path):
    """
    A second post while an update runs starts nothing.
    """
    started: list[object] = []
    update = ReleaseUpdate(
        installer=python_call_update(tmp_path).installer,
        start_installing=started.append,
    )

    update.start(release=NEWER_RELEASE)
    update.start(release=NEWER_RELEASE)

    assert (len(started), update.state) == (1, UpdateState.INSTALLING)


def test_a_failed_update_can_be_started_again(tmp_path: Path):
    """
    After a failure, the page's button tries again.
    """
    update = python_call_update(tmp_path, 1)
    update.start(release=NEWER_RELEASE)

    update.installer = InstallerOfPythonCalls(
        service=running_service(tmp_path),
        uv=tmp_path / "uv",
        environment=ServiceEnvironment(directory=tmp_path / "plan-site"),
        move_arguments=MOVE_ARGUMENTS,
        exit_codes=(0,),
    )
    update.start(release=NEWER_RELEASE)

    assert (update.state, update.failure) == (UpdateState.RESTARTING, None)


# %% starting a call that outlives the service on Windows


@pytest.mark.skipif(sys.platform != "win32", reason="the start is Windows' own")
def test_a_detached_start_runs_its_command_without_waiting_for_it(tmp_path: Path):
    """
    The command runs, though the start returned before it ended.
    """
    marker = tmp_path / "ran"
    command = ProgramCall(
        program=sys.executable,
        arguments=(
            "-c",
            "import pathlib, sys; pathlib.Path(sys.argv[1]).touch()",
            str(marker),
        ),
    )

    detached_start.DetachedStart(command=command).start()

    deadline = time.monotonic() + 30
    while not marker.exists() and time.monotonic() < deadline:
        time.sleep(0.1)
    assert marker.exists()
