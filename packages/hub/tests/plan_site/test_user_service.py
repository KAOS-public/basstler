"""
Tests for installing the local plan site as a systemd user unit.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from basstler.environment import OperatingSystemVariable
from basstler.github.release_version import ReleaseVersion
from basstler.environment import UserDirectoryVariable
from basstler.plan_site.exceptions import (
    UserServiceInstallError,
    UserServiceRemovalError,
)
from basstler.plan_site.user_service import SystemctlWord, SystemdUserService

from basstler_testing.constants.environment import ServiceControllerStubVariable
from basstler_testing.executable_stubs import NEEDS_SCRIPT_AS_EXECUTABLE
from basstler.program_call import ProgramCall
from basstler.text_file import TextFile

# %% the unit


@pytest.fixture
def service(tmp_path: Path) -> SystemdUserService:
    """
    A service whose command needs quoting, writing its unit under *tmp_path*.
    """
    return SystemdUserService(
        command=ProgramCall(
            program="/an env/python", arguments=("-m", "module", "100%", "$HOME")
        ),
        unit_directory=tmp_path / "units",
        search_path="/usr/bin",
    )


def test_the_unit_runs_the_command_with_every_word_quoted(service: SystemdUserService):
    """
    Each word of the command is quoted, and systemd's ``%`` and ``$`` are escaped.
    """
    unit = service.render()

    assert 'ExecStart="/an env/python" "-m" "module" "100%%" "$$HOME"' in unit
    assert 'Environment="PATH=/usr/bin"' in unit


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_installing_writes_the_unit_then_enables_and_restarts_it(
    service: SystemdUserService, systemctl_log: Path
):
    """
    Installing writes the unit, then reloads systemd and enables and restarts it.
    """
    service.install()

    assert TextFile(path=service.unit_path).read().strip() == service.render()
    assert TextFile(path=systemctl_log).read().splitlines() == [
        "--user daemon-reload",
        f"--user enable {service.unit_name}",
        f"--user restart {service.unit_name}",
    ]


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_refusing_systemctl_stops_the_installation(
    service: SystemdUserService,
    systemctl_log: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    A ``systemctl`` that fails stops the installation with its error.
    """
    monkeypatch.setenv("STUB_SYSTEMCTL_EXIT_CODE", "1")

    with pytest.raises(UserServiceInstallError):
        service.install()


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_service_whose_start_was_refused_is_still_to_be_moved(
    systemctl_log: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """
    The written unit records no release it never started on, so the next try starts it.
    """
    environment = {
        UserDirectoryVariable.CONFIGURATION_HOME.variable: str(tmp_path / "config")
    }
    release = ReleaseVersion(major=4, minor=8, patch=0)
    service = SystemdUserService.from_current_user(
        command=ProgramCall(program=sys.executable),
        release=release,
        environment=environment,
    )
    monkeypatch.setenv("STUB_SYSTEMCTL_EXIT_CODE", "1")
    with pytest.raises(UserServiceInstallError):
        service.install()

    installed = SystemdUserService.installed_for_current_user(environment=environment)

    assert installed.should_move_to(release=release)


def test_a_computer_without_systemd_is_told_so(
    service: SystemdUserService, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """
    Without ``systemctl`` on the path, the installation says systemd is missing.
    """
    monkeypatch.setenv("PATH", str(tmp_path))

    with pytest.raises(UserServiceInstallError):
        service.install()

    assert not service.unit_path.exists()


# %% reading the installed unit


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_the_installed_command_reads_back_as_it_was_given(
    service: SystemdUserService, systemctl_log: Path
):
    """
    The command an installed unit runs reads back word for word, quoting undone.
    """
    service.install()

    assert service.installed_command() == service.command


def test_with_no_unit_installed_there_is_no_installed_command(
    service: SystemdUserService,
):
    """
    Before the unit is installed, it runs no command.
    """
    assert service.installed_command() is None


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_the_installed_unit_reads_back_as_the_service_that_installed_it(
    systemctl_log: Path, tmp_path: Path
):
    """
    The installed unit reads back with its command, its ``PATH`` and its release.
    """
    environment = {
        UserDirectoryVariable.CONFIGURATION_HOME.variable: str(tmp_path / "config"),
        OperatingSystemVariable.EXECUTABLE_SEARCH_PATH: "/an env/bin:/usr/bin",
    }
    service = SystemdUserService.from_current_user(
        command=ProgramCall(
            program="/an env/python", arguments=("-m", "module", "100%", "$HOME")
        ),
        release=ReleaseVersion(major=4, minor=8, patch=0),
        environment=environment,
    )
    service.install()

    assert (
        SystemdUserService.installed_for_current_user(environment=environment)
        == service
    )


def test_with_no_unit_installed_no_service_reads_back(tmp_path: Path):
    """
    Before a unit is installed, there is no installed service.
    """
    environment = {
        UserDirectoryVariable.CONFIGURATION_HOME.variable: str(tmp_path / "config")
    }

    assert (
        SystemdUserService.installed_for_current_user(environment=environment) is None
    )


# %% removing the service


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_uninstalling_stops_the_service_for_good_and_removes_its_unit(
    service: SystemdUserService, systemctl_log: Path
):
    """
    The service is stopped now and no longer started at a login, and its unit is gone.
    """
    service.install()
    assert service.installed_command() == service.command

    service.uninstall()

    assert TextFile(path=systemctl_log).read().splitlines()[-1] == (
        f"{SystemctlWord.USER} {SystemctlWord.DISABLE} {SystemctlWord.NOW} "
        f"{service.unit_name}"
    )
    assert service.installed_command() is None


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_service_systemctl_refuses_to_stop_stays_installed(
    service: SystemdUserService, systemctl_log: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    The unit stays, so the service can be uninstalled once ``systemctl`` answers.
    """
    service.install()
    monkeypatch.setenv(ServiceControllerStubVariable.EXIT_CODE, "1")
    assert service.installed_command() == service.command

    with pytest.raises(UserServiceRemovalError):
        service.uninstall()

    assert service.installed_command() == service.command


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_unit_no_user_manager_can_remove_is_named(
    service: SystemdUserService, systemctl_log: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    Without a user manager the installation fails and leaves the unit, and so does every
    removal: its file is deleted by hand.
    """
    monkeypatch.setenv(ServiceControllerStubVariable.EXIT_CODE, "1")
    with pytest.raises(UserServiceInstallError):
        service.install()
    assert service.unit_path.is_file()

    with pytest.raises(UserServiceRemovalError) as refused:
        service.uninstall()

    assert service.unit_path.as_posix() in refused.value.suggest_correction()


def test_without_systemctl_a_service_is_not_uninstalled(
    service: SystemdUserService, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """
    With nothing to stop the service with, its unit stays.
    """
    service.write_definition()
    monkeypatch.setenv(OperatingSystemVariable.EXECUTABLE_SEARCH_PATH, str(tmp_path))
    assert service.installed_command() == service.command

    with pytest.raises(UserServiceRemovalError):
        service.uninstall()

    assert service.installed_command() == service.command


# %% following a newer release


@pytest.mark.parametrize(
    ("installed_release", "interpreter_exists", "moves"),
    [
        (ReleaseVersion(major=4, minor=7, patch=0), True, True),
        (None, True, True),
        (ReleaseVersion(major=4, minor=8, patch=0), True, False),
        (ReleaseVersion(major=4, minor=9, patch=0), True, False),
        (ReleaseVersion(major=4, minor=8, patch=0), False, True),
    ],
)
def test_a_service_moves_to_a_newer_release_or_off_a_removed_interpreter(
    tmp_path: Path,
    installed_release: ReleaseVersion | None,
    interpreter_exists: bool,
    moves: bool,
):
    """
    A service serving an older or unrecorded release moves to release 4.8.0, and so does
    one whose interpreter is gone; an equal or newer one stays.
    """
    interpreter = tmp_path / "python"
    if interpreter_exists:
        TextFile(path=interpreter).write(text="")
    service = SystemdUserService(
        command=ProgramCall(program=str(interpreter), arguments=("-m", "module")),
        unit_directory=tmp_path / "units",
        search_path="/usr/bin",
        release=installed_release,
    )

    assert (
        service.should_move_to(release=ReleaseVersion(major=4, minor=8, patch=0))
        == moves
    )
