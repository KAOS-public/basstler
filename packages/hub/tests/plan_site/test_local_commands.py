"""
Tests for the ``basstler plan-site`` commands' settings.
"""

from __future__ import annotations

from dataclasses import replace
import subprocess
import os
import socket
import sys
import webbrowser
from pathlib import Path

import pytest

from basstler.git.commands import GitCommandFailed, GitCommandRunner
from basstler.git.remote import Remote
from basstler.git.remote_branch import RemoteBranch
from basstler.git_subcommand import GitSubcommand
from basstler.github.repository import Repository
from basstler.plan_site import local_commands
from basstler.plan_site.desktop_launcher import DesktopLauncher, StartMenuShortcut
from basstler.environment import OperatingSystemVariable, UserDirectoryVariable
from basstler.plan_site.exceptions import LocalSitePortTaken
from basstler.plan_site.local_commands import (
    Desktop,
    LocalSiteCommand,
    ServeOption,
    ServeSettings,
    install_service,
    open_site,
    plan_site_app,
    serve,
    uninstall_service,
    update_service,
)
from basstler.github.release_version import ReleaseVersion
from basstler.plan_site.logon_task import LogonTaskService, ScheduledTaskWord
from basstler.plan_site.release_update import ServiceEnvironment
from basstler.plan_site.user_service import SystemctlWord, SystemdUserService
from basstler.plan_site.local_server import LocalSiteServer
from basstler.plan_site.hub import PlanHub
from basstler.plan_site.locations import (
    LocalBuildLocation,
    SiteProjectLocation,
    UserServiceLocation,
)
from basstler.setup.environment import SetupBasstlerVariable
from basstler.shell_configuration import PersonalNotesSetting
from basstler.text_file import TextFile

from basstler_testing.constants.stack import RemoteName
from basstler_testing.fork_checkout import ForkCheckout
from basstler_testing.network_timeout import forbid_runners_with_network_timeout
from basstler_testing.executable_stubs import NEEDS_SCRIPT_AS_EXECUTABLE


def test_the_service_runs_serve_with_the_settings_it_was_installed_with():
    """
    The installed service's command parses back into the settings it was installed with.
    """
    settings = ServeSettings(
        port=9000,
        stale_after_minutes=10,
        registry=Repository(owner="owner", name="notes"),
        repository=(
            Repository(owner="owner", name="a"),
            Repository(owner="owner", name="b"),
        ),
    )

    command = settings.service_command()

    assert command.words[:3] == (sys.executable, "-m", local_commands.__name__)
    _, bound, _ = plan_site_app.parse_args(list(command.arguments[2:]))
    assert bound.kwargs["settings"] == settings


def test_a_directory_that_is_no_checkout_names_no_registry(tmp_path: Path):
    """
    Outside a git checkout, no registry is read from notes.
    """
    assert ServeSettings().registry_of_checkout(project_root=tmp_path) is None


def list_registry(checkout: ForkCheckout) -> Repository:
    """
    Write a hub file naming a registry onto the checkout's notes branch.

    :return: The registry.
    """
    registry = Repository(owner="an-owner", name="a-registry")
    hub = PlanHub(registry=registry.full_name)
    RemoteBranch(
        repository=Remote(
            git=GitCommandRunner(working_directory=checkout.project_root),
            location=RemoteName.ORIGIN,
        ),
        name=PersonalNotesSetting.BRANCH.default,
    ).write(
        files={SiteProjectLocation.PLAN_HUB.as_posix(): hub.to_text()},
        message="Name the registry",
    )
    return registry


def test_notes_kept_at_an_address_name_the_registry(fork_checkout: ForkCheckout):
    """
    Notes may be kept in a repository the checkout names by its address alone.
    """
    registry = list_registry(fork_checkout)
    git = GitCommandRunner(working_directory=fork_checkout.project_root)
    git.run(
        GitSubcommand.CONFIGURATION,
        PersonalNotesSetting.REMOTE.git_config_key,
        git.configured_remote_url(remote=RemoteName.ORIGIN),
    )

    assert (
        ServeSettings.registry_of_checkout(project_root=fork_checkout.project_root)
        == registry
    )


@pytest.fixture
def checkout_with_unreachable_notes(
    fork_checkout: ForkCheckout, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """
    Run in a checkout whose notes name a registry and cannot be reached.

    :return: Where the notes are looked for.
    """
    list_registry(fork_checkout)
    unreachable = tmp_path / "gone.git"
    fork_checkout.run_git(
        GitSubcommand.CONFIGURATION,
        PersonalNotesSetting.REMOTE.git_config_key,
        unreachable.as_posix(),
    )
    monkeypatch.chdir(fork_checkout.project_root)
    return unreachable


def test_a_registry_that_cannot_be_read_is_not_left_out_of_the_service(
    checkout_with_unreachable_notes: Path,
):
    """
    An installed service keeps its options, so it would miss the registry for good.
    """
    with pytest.raises(GitCommandFailed):
        ServeSettings().add_checkout_registry()


def test_serving_without_the_registry_it_could_not_read_says_so(
    checkout_with_unreachable_notes: Path, capsys: pytest.CaptureFixture[str]
):
    """
    The last build can be served without a connection, so serving goes on.
    """
    settings = ServeSettings().add_reachable_checkout_registry()

    warning, *_ = capsys.readouterr().err.splitlines()
    assert settings == ServeSettings()
    assert checkout_with_unreachable_notes.as_posix() in warning


def test_serving_without_the_registry_names_the_option_that_gives_it(
    checkout_with_unreachable_notes: Path, capsys: pytest.CaptureFixture[str]
):
    """
    Naming the registry needs no notes.
    """
    ServeSettings().add_reachable_checkout_registry()

    assert ServeOption.REGISTRY in capsys.readouterr().err


def test_serving_without_the_registry_names_the_policy_that_ranks(
    checkout_with_unreachable_notes: Path, capsys: pytest.CaptureFixture[str]
):
    """
    The owner's own policy is in the notes that could not be read.
    """
    ServeSettings().add_reachable_checkout_registry()

    assert "default priority policy" in capsys.readouterr().err


# %% where builds are kept


def test_builds_are_kept_in_the_user_cache_one_directory_per_port(tmp_path: Path):
    """
    Builds outlive the server, so a restart serves the last one at once.
    """
    settings = ServeSettings(port=9000)

    directory = settings.builds_directory(
        environment={UserDirectoryVariable.CACHE_HOME.variable: str(tmp_path)}
    )

    assert directory == tmp_path / LocalBuildLocation.BUILDS / "port-9000"


def test_without_a_cache_directory_set_builds_go_under_the_home_directory(
    home_directory: Path,
):
    """
    With ``XDG_CACHE_HOME`` unset, the user's cache is ``~/.cache``.
    """
    directory = ServeSettings(port=9000).builds_directory(environment={})

    assert directory.parent == home_directory / ".cache" / LocalBuildLocation.BUILDS


# %% opening the site


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_installing_the_service_also_installs_the_launcher(
    systemctl_log: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    Once installed, the site is opened from the desktop's apps, with no address to keep.
    """
    monkeypatch.setenv(
        UserDirectoryVariable.CONFIGURATION_HOME.variable, str(tmp_path / "config")
    )
    monkeypatch.setenv(UserDirectoryVariable.DATA_HOME.variable, str(tmp_path / "data"))
    monkeypatch.chdir(tmp_path)
    settings = ServeSettings(port=9000)

    install_service(settings=settings)

    launcher = DesktopLauncher.from_current_user(
        url=LocalSiteServer.url_on_port(port=settings.port)
    )
    assert TextFile(path=launcher.entry_path).read() == f"{launcher.render()}\n"


def test_opening_the_site_opens_its_address_in_the_browser(
    monkeypatch: pytest.MonkeyPatch,
):
    """
    ``open`` names the address, so nobody has to remember it.
    """
    opened = []
    monkeypatch.setattr(webbrowser, "open", opened.append)

    open_site(port=9000)

    assert opened == [LocalSiteServer.url_on_port(port=9000)]


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_opening_the_site_opens_the_port_the_installed_service_serves(
    systemctl_log: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    ``install-service`` names ``open`` without a port, whichever port it was given.
    """
    monkeypatch.setenv(
        UserDirectoryVariable.CONFIGURATION_HOME.variable, str(tmp_path / "config")
    )
    monkeypatch.setenv(UserDirectoryVariable.DATA_HOME.variable, str(tmp_path / "data"))
    monkeypatch.chdir(tmp_path)
    settings = ServeSettings(port=free_port())
    install_service(settings=settings)
    opened = []
    monkeypatch.setattr(webbrowser, "open", opened.append)

    plan_site_app([LocalSiteCommand.OPEN], result_action="return_value")

    assert opened == [LocalSiteServer.url_on_port(port=settings.port)]


def test_opening_the_site_with_no_service_opens_the_port_serve_uses_by_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    A site served by hand is opened where ``serve`` serves it unless told otherwise.
    """
    monkeypatch.setenv(
        UserDirectoryVariable.CONFIGURATION_HOME.variable, str(tmp_path / "config")
    )
    opened = []
    monkeypatch.setattr(webbrowser, "open", opened.append)

    plan_site_app([LocalSiteCommand.OPEN], result_action="return_value")

    assert opened == [LocalSiteServer.url_on_port(port=ServeSettings().port)]


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_installing_on_a_port_another_server_holds_is_refused(
    systemctl_log: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    A service that could never bind its port is not installed as if it had started.
    """
    monkeypatch.setenv(
        UserDirectoryVariable.CONFIGURATION_HOME.variable, str(tmp_path / "config")
    )
    monkeypatch.setenv("STUB_SYSTEMCTL_EXIT_CODE", "3")
    monkeypatch.chdir(tmp_path)
    with socket.socket() as holder:
        holder.bind(("127.0.0.1", 0))
        holder.listen()
        port = holder.getsockname()[1]

        with pytest.raises(LocalSitePortTaken):
            install_service(settings=ServeSettings(port=port))

    assert not (tmp_path / "config").exists()


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_reinstalling_while_the_service_itself_holds_the_port_restarts_it(
    systemctl_log: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    The port the running service holds is no reason to refuse installing it anew.
    """
    monkeypatch.setenv(
        UserDirectoryVariable.CONFIGURATION_HOME.variable, str(tmp_path / "config")
    )
    monkeypatch.setenv(UserDirectoryVariable.DATA_HOME.variable, str(tmp_path / "data"))
    monkeypatch.chdir(tmp_path)
    with socket.socket() as holder:
        holder.bind(("127.0.0.1", 0))
        holder.listen()

        install_service(settings=ServeSettings(port=holder.getsockname()[1]))

    assert TextFile(path=systemctl_log).read().splitlines()[-1] == (
        f"{SystemctlWord.USER} {SystemctlWord.RESTART} "
        f"{UserServiceLocation.PLAN_SITE_UNIT.name}"
    )


# %% removing the service


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_uninstalling_the_service_removes_what_installing_it_added(
    systemctl_log: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    Neither the service nor the desktop's launcher is left.
    """
    monkeypatch.setenv(
        UserDirectoryVariable.CONFIGURATION_HOME.variable, str(tmp_path / "config")
    )
    monkeypatch.setenv(UserDirectoryVariable.DATA_HOME.variable, str(tmp_path / "data"))
    monkeypatch.chdir(tmp_path)
    port = free_port()
    plan_site_app(
        [LocalSiteCommand.INSTALL_SERVICE, ServeOption.PORT, str(port)],
        result_action="return_value",
    )
    launcher = DesktopLauncher.from_current_user(
        url=LocalSiteServer.url_on_port(port=port)
    )
    assert SystemdUserService.installed_for_current_user() is not None
    assert launcher.entry_path.is_file()

    plan_site_app([LocalSiteCommand.UNINSTALL_SERVICE], result_action="return_value")

    assert SystemdUserService.installed_for_current_user() is None
    assert not launcher.entry_path.exists()


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_uninstalling_with_no_service_installed_stops_nothing(
    systemctl_log: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    ``systemctl``, which would refuse to stop an unknown service, is not called.
    """
    monkeypatch.setenv(
        UserDirectoryVariable.CONFIGURATION_HOME.variable, str(tmp_path / "config")
    )
    monkeypatch.setenv(UserDirectoryVariable.DATA_HOME.variable, str(tmp_path / "data"))

    uninstall_service()

    assert not systemctl_log.exists()


@pytest.fixture
def installed_service(
    systemctl_log: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> SystemdUserService:
    """
    :return: The service, installed with its launcher for a user whose directories are
        under *tmp_path*.
    """
    for directory in (
        UserDirectoryVariable.CONFIGURATION_HOME,
        UserDirectoryVariable.DATA_HOME,
        UserDirectoryVariable.CACHE_HOME,
    ):
        monkeypatch.setenv(directory.variable, str(tmp_path / directory.name))
    monkeypatch.setenv(SetupBasstlerVariable.HOME, str(tmp_path / "home"))
    monkeypatch.chdir(tmp_path)
    install_service(settings=ServeSettings(port=free_port()))
    return SystemdUserService.installed_for_current_user()


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_service_deleted_by_hand_leaves_no_launcher(
    installed_service: SystemdUserService, capsys: pytest.CaptureFixture[str]
):
    """
    The launcher goes, and the user is told that nothing was stopped.
    """
    launcher = DesktopLauncher.from_current_user(url="")
    assert launcher.entry_path.is_file()
    installed_service.unit_path.unlink()

    uninstall_service()

    assert not launcher.entry_path.exists()
    printed = capsys.readouterr().out
    assert launcher.entry_path.as_posix() in printed
    assert f"`basstler plan-site {LocalSiteCommand.INSTALL_SERVICE}`" in printed


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_unit_edited_by_hand_can_be_uninstalled(
    installed_service: SystemdUserService,
):
    """
    Removing a service needs nothing its unit says.
    """
    unit = TextFile(path=installed_service.unit_path)
    edited = unit.read().replace("Environment=", 'Environment="A=1" ')
    unit.write(text=edited.replace(f'"{ServeOption.PORT}"', '"--unknown"'))
    assert installed_service.unit_path.is_file()

    uninstall_service()

    assert not installed_service.unit_path.exists()


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_only_what_is_left_is_named_as_left(
    installed_service: SystemdUserService, capsys: pytest.CaptureFixture[str]
):
    """
    The environment updates went into is there, and no build ever was.
    """
    environment = ServiceEnvironment.from_current_user().directory
    environment.mkdir(parents=True)
    assert installed_service.unit_path.is_file()

    uninstall_service()

    printed = capsys.readouterr().out
    assert environment.as_posix() in printed
    assert LocalBuildLocation.BUILDS.as_posix() not in printed


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_server_still_answering_after_the_removal_is_reported(
    installed_service: SystemdUserService, capsys: pytest.CaptureFixture[str]
):
    """
    A server nothing stopped, as one whose task was deleted by hand, keeps its port.
    """
    port = ServeSettings.from_installed_service().port
    assert not LocalSiteServer.port_is_taken(port=port)
    assert installed_service.unit_path.is_file()
    with socket.create_server((LocalSiteServer.loopback_address, port)):
        uninstall_service()

    assert f"port {port}" in capsys.readouterr().err


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_the_builds_left_are_named(
    installed_service: SystemdUserService, capsys: pytest.CaptureFixture[str]
):
    """
    They hold private repositories' plans, so the user is told where they are.
    """
    builds = (
        UserDirectoryVariable.CACHE_HOME.directory(environment=os.environ)
        / LocalBuildLocation.BUILDS
    )
    builds.mkdir(parents=True, exist_ok=True)
    assert builds.as_posix() not in capsys.readouterr().out

    uninstall_service()

    assert builds.as_posix() in capsys.readouterr().out


# %% following the plugin's release


@pytest.fixture
def session_release(monkeypatch: pytest.MonkeyPatch) -> ReleaseVersion:
    """
    :return: The release the running package reports itself as.
    """
    release = ReleaseVersion(major=4, minor=8, patch=0)
    monkeypatch.setattr(
        ReleaseVersion, "installed", classmethod(lambda cls, distribution: release)
    )
    return release


@pytest.fixture
def user_configuration(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """
    :return: The user's configuration directory, where the unit is installed.
    """
    configuration = tmp_path / "config"
    monkeypatch.setenv(
        UserDirectoryVariable.CONFIGURATION_HOME.variable, str(configuration)
    )
    return configuration


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_service_of_an_older_release_moves_to_this_one_keeping_its_settings(
    systemctl_log: Path, user_configuration: Path, session_release: ReleaseVersion
):
    """
    The service is installed anew with this interpreter and release, serving as before
    with the ``PATH`` it had.
    """
    settings = ServeSettings(
        port=9000, registry=Repository.parse(text="owner/registry")
    )
    older = SystemdUserService(
        command=replace(settings.service_command(), program="/gone/python"),
        unit_directory=user_configuration / UserServiceLocation.UNIT_DIRECTORY,
        search_path="/the users/bin",
        release=ReleaseVersion(major=4, minor=7, patch=0),
    )
    older.install()

    update_service()

    assert SystemdUserService.installed_for_current_user() == SystemdUserService(
        command=settings.service_command(),
        unit_directory=older.unit_directory,
        search_path=older.search_path,
        release=session_release,
    )


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_running_service_moves_to_this_release_while_it_holds_its_own_port(
    systemctl_log: Path, user_configuration: Path, session_release: ReleaseVersion
):
    """
    The port the running service holds is freed by its restart, so it is no reason to
    refuse the move.
    """
    with socket.socket() as holder:
        holder.bind((LocalSiteServer.loopback_address, 0))
        holder.listen()
        SystemdUserService.from_current_user(
            command=ServeSettings(port=holder.getsockname()[1]).service_command(),
            release=ReleaseVersion(major=4, minor=7, patch=0),
        ).install()

        update_service()

    assert SystemdUserService.installed_for_current_user().release == session_release


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_service_of_this_release_is_left_running(
    systemctl_log: Path, user_configuration: Path, session_release: ReleaseVersion
):
    """
    A service already on this release is not restarted.
    """
    SystemdUserService.from_current_user(
        command=ServeSettings(port=9000).service_command(), release=session_release
    ).install()
    calls = TextFile(path=systemctl_log).read()

    update_service()

    assert TextFile(path=systemctl_log).read() == calls


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_without_an_installed_service_none_is_installed(
    systemctl_log: Path, user_configuration: Path, session_release: ReleaseVersion
):
    """
    Following the release never installs a service nobody asked for.
    """
    update_service()

    assert SystemdUserService.installed_for_current_user() is None


# %% on Windows


@pytest.fixture
def windows_desktop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Desktop:
    """
    :return: The Windows desktop, as the one of this computer, with an account logged
        on and its directories under *tmp_path*.
    """
    monkeypatch.setattr(
        Desktop, "from_this_computer", classmethod(lambda cls: cls.WINDOWS)
    )
    monkeypatch.setenv(OperatingSystemVariable.WINDOWS_USER_DOMAIN, "WORKSTATION")
    monkeypatch.setenv(OperatingSystemVariable.WINDOWS_USER_NAME, "ada")
    monkeypatch.setenv(
        UserDirectoryVariable.CONFIGURATION_HOME.variable, str(tmp_path / "config")
    )
    monkeypatch.setenv(
        UserDirectoryVariable.ROAMING_APPLICATION_DATA.variable,
        str(tmp_path / "application-data"),
    )
    monkeypatch.chdir(tmp_path)
    return Desktop.WINDOWS


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_installing_on_windows_starts_a_logon_task_and_adds_a_start_menu_shortcut(
    schtasks_log: Path, windows_desktop: Desktop
):
    """
    On Windows the service is a Task Scheduler task serving with the settings given, and
    the launcher a shortcut in the Start Menu.
    """
    settings = ServeSettings(port=free_port())

    install_service(settings=settings)

    installed = LogonTaskService.installed_for_current_user()
    assert installed.command == settings.service_command()
    assert TextFile(path=schtasks_log).read().splitlines()[-1] == (
        f"{ScheduledTaskWord.RUN} {ScheduledTaskWord.TASK_NAME} {installed.task_name}"
    )
    shortcut = StartMenuShortcut.from_current_user(
        url=LocalSiteServer.url_on_port(port=settings.port)
    )
    assert TextFile(path=shortcut.entry_path).read() == f"{shortcut.render()}\n"


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_uninstalling_on_windows_removes_the_logon_task_and_the_start_menu_shortcut(
    schtasks_log: Path, windows_desktop: Desktop
):
    """
    On Windows the Task Scheduler forgets the task, and nothing installing it wrote is
    left.
    """
    settings = ServeSettings(port=free_port())
    install_service(settings=settings)
    installed = LogonTaskService.installed_for_current_user()
    shortcut = StartMenuShortcut.from_current_user(
        url=LocalSiteServer.url_on_port(port=settings.port)
    )
    assert shortcut.entry_path.is_file()
    assert all(file.is_file() for file in installed.definition_files)

    uninstall_service()

    assert TextFile(path=schtasks_log).read().splitlines()[-1] == (
        f"{ScheduledTaskWord.DELETE} {ScheduledTaskWord.TASK_NAME} "
        f"{installed.task_name} {ScheduledTaskWord.WITHOUT_ASKING}"
    )
    assert not shortcut.entry_path.exists()
    assert not installed.definition_path.exists()
    assert not installed.record_path.exists()


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_logon_task_whose_files_are_gone_is_still_uninstalled(
    schtasks_log: Path, windows_desktop: Desktop
):
    """
    The Task Scheduler, not the files, knows whether the task still starts.
    """
    install_service(settings=ServeSettings(port=free_port()))
    for file in LogonTaskService.installed_for_current_user().definition_files:
        assert file.is_file()
        file.unlink()

    uninstall_service()

    last_call = TextFile(path=schtasks_log).read().splitlines()[-1]
    assert last_call.startswith(ScheduledTaskWord.DELETE)


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_logon_task_of_an_older_release_moves_to_this_one_keeping_its_settings(
    schtasks_log: Path, windows_desktop: Desktop, session_release: ReleaseVersion
):
    """
    On Windows too, the service is installed anew with this interpreter and release,
    serving as before.
    """
    settings = ServeSettings(
        port=9000, registry=Repository.parse(text="owner/registry")
    )
    older = LogonTaskService.from_current_user(
        command=replace(settings.service_command(), program="C:\\gone\\python.exe"),
        release=ReleaseVersion(major=4, minor=7, patch=0),
    )
    older.install()

    update_service()

    assert LogonTaskService.installed_for_current_user() == LogonTaskService(
        command=settings.service_command(),
        directory=older.directory,
        account=older.account,
        release=session_release,
    )


def test_a_port_held_while_the_service_does_not_run_stops_the_move_and_says_so(
    windows_desktop: Desktop,
    session_release: ReleaseVersion,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
):
    """
    A server the service does not run, such as one an earlier task left behind, holds
    the port: the move is refused, so it is tried again once the port is free.
    """
    with socket.socket() as holder:
        holder.bind((LocalSiteServer.loopback_address, 0))
        holder.listen()
        older = LogonTaskService.from_current_user(
            command=ServeSettings(port=holder.getsockname()[1]).service_command(),
            release=ReleaseVersion(major=4, minor=7, patch=0),
        )
        older.write_definition()
        monkeypatch.setenv("PATH", str(tmp_path))

        with pytest.raises(LocalSitePortTaken):
            update_service()

    assert LogonTaskService.installed_for_current_user() == older


# %% the module run as a program


def free_port() -> int:
    """
    :return: A port of the loopback address no server listens on.
    """
    with socket.socket() as probe:
        probe.bind((LocalSiteServer.loopback_address, 0))
        return probe.getsockname()[1]


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_installing_by_running_the_module_installs_a_service_running_the_module(
    systemctl_log: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    Run as ``python -m``, as basstler tells the user to, the installed service names the
    module itself, not ``__main__``.
    """
    configuration = tmp_path / "config"
    monkeypatch.setenv(
        UserDirectoryVariable.CONFIGURATION_HOME.variable, str(configuration)
    )
    monkeypatch.setenv(UserDirectoryVariable.DATA_HOME.variable, str(tmp_path / "data"))
    port = free_port()

    subprocess.run(
        [
            sys.executable,
            "-m",
            local_commands.__name__,
            LocalSiteCommand.INSTALL_SERVICE,
            ServeOption.PORT,
            str(port),
        ],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        encoding="utf-8",
    )

    installed = SystemdUserService.installed_for_current_user()
    assert installed.command == ServeSettings(port=port).service_command()


# %% ports another server holds


def test_serving_on_a_port_another_server_holds_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    ``serve`` says the port is taken, and how to find what holds it.
    """
    monkeypatch.setenv(
        UserDirectoryVariable.CACHE_HOME.variable, str(tmp_path / "cache")
    )
    monkeypatch.chdir(tmp_path)
    with socket.socket() as holder:
        holder.bind((LocalSiteServer.loopback_address, 0))
        holder.listen()

        with pytest.raises(LocalSitePortTaken):
            serve(settings=ServeSettings(port=holder.getsockname()[1]))


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_moving_the_running_service_to_a_port_another_server_holds_is_refused(
    systemctl_log: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    The running service holds only the port it was installed on, so another taken port
    is still refused.
    """
    monkeypatch.setenv(
        UserDirectoryVariable.CONFIGURATION_HOME.variable, str(tmp_path / "config")
    )
    monkeypatch.setenv(UserDirectoryVariable.DATA_HOME.variable, str(tmp_path / "data"))
    monkeypatch.chdir(tmp_path)
    install_service(settings=ServeSettings(port=free_port()))
    with socket.socket() as holder:
        holder.bind((LocalSiteServer.loopback_address, 0))
        holder.listen()

        with pytest.raises(LocalSitePortTaken):
            install_service(settings=ServeSettings(port=holder.getsockname()[1]))


def test_reading_the_registry_of_a_checkout_builds_no_runner_with_the_network_timeout(
    tmp_path: Path, monkeypatch
):
    """
    The commands that serve the site are the user's, not a hook's, so they wait as long
    as the notes take.
    """
    forbid_runners_with_network_timeout(monkeypatch)

    ServeSettings.registry_of_checkout(project_root=tmp_path)
