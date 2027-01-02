"""
The ``basstler plan-site`` commands: serving the plan site on this computer.
"""

from __future__ import annotations

import os
import sys
import threading
import webbrowser
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import timedelta
from enum import Enum, StrEnum
from itertools import pairwise
from pathlib import Path
from typing import Annotated

from cyclopts import App, Parameter

from basstler.git.commands import GitCommandRunner
from basstler.git.remote_branch import RemoteBranch
from basstler.git_subcommand import GitSubcommand
from basstler.github.login_lending import GitHubLoginLendingRunner
from basstler.github.basstler_project import BasstlerProject
from basstler.github.release_version import PublishedReleases, ReleaseVersion
from basstler.github.remote import GitHubRemote
from basstler.github.repository import Repository
from basstler.github.repository_option import RepositoryArguments, RepositoryOption
from basstler.package_map import Distribution
from basstler.plan_site import local_build
from basstler.plan_site.desktop_launcher import (
    DesktopLauncher,
    SiteLauncher,
    StartMenuShortcut,
)
from basstler.environment import UserDirectoryVariable
from basstler.plan_site.exceptions import LocalSitePortTaken
from basstler.plan_site.hub import PlanHub
from basstler.plan_site.local_build import LocalBuildOption
from basstler.plan_site.local_server import LocalSiteServer
from basstler.plan_site.local_site import LocalSite
from basstler.plan_site.locations import LocalBuildLocation, SiteProjectLocation
from basstler.plan_site.release_notice import ReleaseNotice
from basstler.plan_site.release_update import (
    ReleaseInstaller,
    ReleaseUpdate,
    ServiceEnvironment,
)
from basstler.plan_site.logon_task import LogonTaskService
from basstler.plan_site.user_service import SystemdUserService, UserService
from basstler.program_call import ProgramCall
from basstler.setup.plugin_updates import SessionPluginRecord
from basstler.shell_configuration import PersonalNotesSetting
from basstler.standard_streams import StandardStreamHandler
from basstler.git_option import GitOption

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its commands print through.
"""

# %% what keeps the site at hand on this computer


@dataclass(frozen=True)
class LoginIntegration:
    """
    How one kind of desktop keeps a command running from every login and lists a
    launcher among the user's apps.
    """

    service_kind: type[UserService]
    """
    The service that keeps the command running.
    """

    launcher_kind: type[SiteLauncher]
    """
    The launcher the desktop lists.
    """


class Desktop(LoginIntegration, Enum):
    """
    The kinds of desktop the plan site can be installed on.
    """

    FREEDESKTOP = SystemdUserService, DesktopLauncher
    """
    A desktop following the freedesktop.org standards, as Linux ones do.
    """

    WINDOWS = LogonTaskService, StartMenuShortcut
    """
    Windows.
    """

    @classmethod
    def from_this_computer(cls) -> Desktop:
        """
        :return: The desktop of the computer this runs on.
        """
        return cls.WINDOWS if sys.platform == "win32" else cls.FREEDESKTOP


# %% the settings


class LocalSiteCommand(StrEnum):
    """
    The ``plan-site`` commands, by name.
    """

    SERVE = "serve"
    """
    Serve the site until stopped.
    """

    INSTALL_SERVICE = "install-service"
    """
    Keep the site served from every login, with a launcher that opens it.
    """

    UNINSTALL_SERVICE = "uninstall-service"
    """
    Stop serving the site and remove the service and its launcher.
    """

    OPEN = "open"
    """
    Open the served site in the browser.
    """

    UPDATE_SERVICE = "update-service"
    """
    Move the installed service onto this release.
    """


class ServeOption(StrEnum):
    """
    The options the installed service passes back to ``serve``.
    """

    PORT = "--port"
    STALE_AFTER_MINUTES = "--stale-after-minutes"
    REGISTRY = "--registry"
    REPOSITORY = "--repository"


@Parameter(name="*")
@dataclass(frozen=True, kw_only=True)
class ServeSettings:
    """
    How the plan site is served on this computer.
    """

    port: int = 8765
    """
    The port on 127.0.0.1 the site is served from.
    """

    stale_after_minutes: float = 5
    """
    How old a build may be before viewing a page builds again.
    """

    registry: RepositoryOption = None
    """
    The repository whose notes hold the hub file, by default the one this checkout's
    notes name.
    """

    repository: RepositoryArguments = ()
    """
    The only repositories to show; by default every one you can read that has plans, and
    the hub's.
    """

    @staticmethod
    def notes_branch_of_checkout(*, project_root: Path) -> RemoteBranch | None:
        """
        :param project_root: The directory the command runs in.
        :return: The checkout's notes branch, ``None`` when it is no checkout or has no
            remote of the name its notes are set to.
        """
        git = GitCommandRunner(working_directory=project_root)
        if not git.attempt(
            GitSubcommand.REVISION_PARSE, GitOption.GIT_DIRECTORY
        ).succeeded:
            return None
        notes_remote = PersonalNotesSetting.REMOTE.resolve(
            project_root=project_root, environment=os.environ
        )
        if git.is_unknown_remote_name(remote=notes_remote):
            return None
        return RemoteBranch(
            repository=GitHubRemote(
                git=GitHubLoginLendingRunner(working_directory=project_root),
                location=notes_remote,
            ),
            name=PersonalNotesSetting.BRANCH.resolve(
                project_root=project_root, environment=os.environ
            ),
        )

    @classmethod
    def registry_of_checkout(cls, *, project_root: Path) -> Repository | None:
        """
        :param project_root: The directory the command runs in.
        :return: The registry the checkout's notes name, ``None`` when it has no notes
            or they hold no hub file.
        :raises GitCommandFailed: If the notes cannot be read.
        """
        notes_branch = cls.notes_branch_of_checkout(project_root=project_root)
        if notes_branch is None:
            return None
        hub = PlanHub.from_yaml(
            text=notes_branch.read_file(path=SiteProjectLocation.PLAN_HUB)
        )
        if hub is None or hub.registry is None:
            return None
        return Repository.parse(text=hub.registry)

    def builds_directory(self, *, environment: Mapping[str, str] = os.environ) -> Path:
        """
        :param environment: The environment naming the user's cache directory.
        :return: Where the server on :attr:`port` keeps its builds across restarts.
        """
        return (
            UserDirectoryVariable.CACHE_HOME.directory(environment=environment)
            / LocalBuildLocation.BUILDS
            / f"port-{self.port}"
        )

    def selection_options(self) -> tuple[str, ...]:
        """
        :return: The options choosing the repositories, as the build takes them.
        """
        registry = (
            () if self.registry is None else (ServeOption.REGISTRY, str(self.registry))
        )
        narrowed = tuple(
            word
            for repository in self.repository
            for word in (ServeOption.REPOSITORY, str(repository))
        )
        return (*registry, *narrowed)

    def service_command(self) -> ProgramCall:
        """
        :return: The command that serves with these settings from any directory.
        """
        return ProgramCall(
            program=sys.executable,
            arguments=(
                *self.module_options(),
                LocalSiteCommand.SERVE,
                ServeOption.PORT,
                str(self.port),
                ServeOption.STALE_AFTER_MINUTES,
                f"{self.stale_after_minutes:g}",
                *self.selection_options(),
            ),
        )

    @staticmethod
    def module_options() -> tuple[str, ...]:
        """
        :return: What the interpreter is started with to run this module's commands.
        """
        return ("-m", __spec__.name)

    @classmethod
    def from_service_command(cls, *, command: ProgramCall) -> ServeSettings:
        """
        :param command: A command :meth:`service_command` made.
        :return: The settings it serves with.
        """
        served = command.arguments[len(cls.module_options()) :]
        _, bound, _ = plan_site_app.parse_args(list(served))
        return bound.kwargs.get("settings", cls())

    @classmethod
    def from_installed_service(cls) -> ServeSettings:
        """
        :return: The settings the installed service serves with; the defaults when none
            is installed.
        """
        service = Desktop.from_this_computer().service_kind.installed_for_current_user()
        if service is None:
            return cls()
        return cls.from_service_command(command=service.command)

    @classmethod
    def port_of_command(cls, *, command: ProgramCall | None) -> int:
        """
        :param command: A service's command, as installed or edited by hand since.
        :return: The port it names, the default when it names none.
        """
        words = () if command is None else command.arguments
        for option, value in pairwise(words):
            if option == ServeOption.PORT and value.isdigit():
                return int(value)
        return cls.port

    def served_by(self, *, service: UserService) -> bool:
        """
        :return: Whether *service* runs now and serves :attr:`port`, so installing it
            anew frees that port.
        """
        if not service.is_active():
            return False
        installed = service.installed_command()
        # A running service that cannot be read is trusted to be on its port.
        return (
            installed is None
            or self.from_service_command(command=installed).port == self.port
        )

    def add_checkout_registry(self) -> ServeSettings:
        """
        :return: These settings, naming the current checkout's registry when none was
            given.
        :raises GitCommandFailed: If the checkout's notes cannot be read.
        """
        if self.registry is not None:
            return self
        return replace(
            self, registry=self.registry_of_checkout(project_root=Path.cwd())
        )

    def add_reachable_checkout_registry(self) -> ServeSettings:
        """
        :meth:`add_checkout_registry`, except that notes that cannot be reached are
        warned about: the site's last build is served without them.
        """
        notes_branch = (
            self.notes_branch_of_checkout(project_root=Path.cwd())
            if self.registry is None
            else None
        )
        if notes_branch is None:
            return self
        listing = notes_branch.listing_attempt()
        if not listing.succeeded:
            logger.warning(
                "The personal notes could not be read, so the site is built without "
                "the repositories their hub file lists, and the default priority policy "
                "ranks what to work on next instead of any policy the notes hold. Start "
                "this command again once the notes can be read, "
                f"or name the registry with {ServeOption.REGISTRY}. Git's answer: "
                f"{listing.error_output}"
            )
            return self
        return self.add_checkout_registry()


# %% following the session's release


@dataclass(frozen=True, kw_only=True)
class ServiceMove:
    """
    The installed service's move onto the release this interpreter runs.
    """

    installed: UserService
    """
    The service as it is installed.
    """

    release: ReleaseVersion
    """
    The release it is to serve.
    """

    @classmethod
    def pending(cls) -> ServiceMove | None:
        """
        :return: The move still to make, ``None`` when no service is installed or it
            already serves this release.
        """
        release = ReleaseVersion.installed(distribution=Distribution.HUB)
        installed = (
            Desktop.from_this_computer().service_kind.installed_for_current_user()
        )
        if (
            release is None
            or installed is None
            or not installed.should_move_to(release=release)
        ):
            return None
        return cls(installed=installed, release=release)

    def carry_out(self) -> None:
        """
        Serve the service from this interpreter, with the settings and ``PATH`` it had.

        :raises UserServiceInstallError: If the service's controller refuses to restart
            it.
        :raises LocalSitePortTaken: If a server the service does not run listens on its
            port, so the service moved would find it taken.
        """
        settings = ServeSettings.from_service_command(command=self.installed.command)
        if LocalSiteServer.port_is_taken(port=settings.port) and not settings.served_by(
            service=self.installed
        ):
            raise LocalSitePortTaken(port=settings.port)
        replace(
            self.installed, command=settings.service_command(), release=self.release
        ).install()


# %% the commands

plan_site_app = App(
    name="plan-site",
    help="Serve the plan site on this computer, private repositories included.",
)
"""
The ``plan-site`` command group.
"""


@plan_site_app.command(name=LocalSiteCommand.SERVE)
def serve(*, settings: Annotated[ServeSettings | None, Parameter()] = None) -> None:
    """
    Serve the plan site on 127.0.0.1 until stopped, from the last build kept on disk
    while a new one is built.

    A page view rebuilds a stale site; the page's Refresh button rebuilds at once. Run
    as the installed service, its page's Update button updates it to a newer release.

    :param settings: How to serve it; :class:`ServeSettings`' defaults when none is
        given.
    :raises LocalSitePortTaken: If another server listens on its port.
    """
    settings = (settings or ServeSettings()).add_reachable_checkout_registry()
    if LocalSiteServer.port_is_taken(port=settings.port):
        raise LocalSitePortTaken(port=settings.port)
    build = local_build.SubprocessSiteBuild(
        command=(
            sys.executable,
            "-m",
            local_build.__name__,
            LocalBuildOption.SITE_URL,
            LocalSiteServer.url_on_port(port=settings.port),
            *settings.selection_options(),
        )
    )
    site = LocalSite(
        site_build=build,
        directory=settings.builds_directory(),
        stale_after=timedelta(minutes=settings.stale_after_minutes),
    )
    notice = ReleaseNotice(
        served_release=ReleaseVersion.installed(distribution=Distribution.HUB),
        published=PublishedReleases(
            git=GitCommandRunner(working_directory=Path.cwd()),
            remote=BasstlerProject.repository.clone_url,
        ),
        plugin_record=SessionPluginRecord.path_for_current_user(),
    )
    threading.Thread(target=notice.keep_checking, daemon=True).start()
    installer = ReleaseInstaller.from_running_service(
        service=Desktop.from_this_computer().service_kind.installed_for_current_user(),
        move_arguments=(
            *ServeSettings.module_options(),
            LocalSiteCommand.UPDATE_SERVICE,
        ),
    )
    update = (
        None
        if installer is None or notice.served_release is None
        else ReleaseUpdate(installer=installer)
    )
    with LocalSiteServer(
        site=site, port=settings.port, release_notice=notice, release_update=update
    ) as server:
        site.start()
        logger.info(f"The plan site is served at {server.url}")
        server.serve_forever()


@plan_site_app.command(name=LocalSiteCommand.INSTALL_SERVICE)
def install_service(
    *, settings: Annotated[ServeSettings | None, Parameter()] = None
) -> None:
    """
    Keep ``serve`` running as a service of the user's own, from now and at every login,
    and add a launcher that opens it to the desktop's apps.

    The service is a systemd user unit, and on Windows a Task Scheduler task.

    :param settings: How the service serves; :class:`ServeSettings`' defaults when none
        is given.
    :raises LocalSitePortTaken: If a server other than the installed service listens on
        its port.
    :raises GitCommandFailed: If the checkout's notes cannot be read.
    """
    settings = (settings or ServeSettings()).add_checkout_registry()
    desktop = Desktop.from_this_computer()
    service = desktop.service_kind.from_current_user(
        command=settings.service_command(),
        release=ReleaseVersion.installed(distribution=Distribution.HUB),
    )
    if LocalSiteServer.port_is_taken(port=settings.port) and not settings.served_by(
        service=service
    ):
        raise LocalSitePortTaken(port=settings.port)
    service.install()
    url = LocalSiteServer.url_on_port(port=settings.port)
    launcher = desktop.launcher_kind.from_current_user(url=url)
    launcher.install()
    logger.info(
        f"Installed the service; the plan site is served at {url}. Open it from your "
        f"apps as '{launcher.listed_name}', or with: {sys.executable} -m "
        f"{__spec__.name} {LocalSiteCommand.OPEN}"
    )


def name_left_over_directories(*, settings: ServeSettings) -> None:
    """
    Say which of the directories an installed service used are still there to delete.

    :param settings: The settings the service served with.
    """
    for left_over, directory in (
        (
            "The site's builds, private repositories' plans included,",
            settings.builds_directory().parent,
        ),
        (
            "The environment the site's updates were installed into",
            ServiceEnvironment.from_current_user().directory,
        ),
    ):
        if directory.is_dir():
            logger.info(f"{left_over} can be deleted: {directory.as_posix()}")


@plan_site_app.command(name=LocalSiteCommand.UNINSTALL_SERVICE)
def uninstall_service() -> None:
    """
    Stop the installed service, now and at every login, and remove it and its launcher
    from the desktop's apps, naming what is left for the user to delete.

    :raises UserServiceRemovalError: If the service's controller refuses to stop it.
    """
    desktop = Desktop.from_this_computer()
    # Found by its place alone, so a definition edited by hand is removed too.
    settings = ServeSettings()
    service = desktop.service_kind.from_current_user(command=settings.service_command())
    launcher = desktop.launcher_kind.from_current_user(
        url=LocalSiteServer.url_on_port(port=settings.port)
    )
    has_files = any(file.is_file() for file in service.definition_files)
    if has_files or not service.is_known_unregistered():
        port = settings.port_of_command(command=service.installed_command())
        service.uninstall()
        if LocalSiteServer.port_is_taken(port=port):
            logger.warning(
                f"Removed the service, but something still answers on port {port}. If "
                "that is the plan site, restart the computer to end it."
            )
        else:
            logger.info("Removed the service.")
    elif launcher.entry_path.is_file():
        logger.info(
            f"Removed the launcher {launcher.entry_path.as_posix()} alone: the files "
            "defining the service were already gone, so nothing was stopped. If the "
            f"site is still served, run `basstler plan-site "
            f"{LocalSiteCommand.INSTALL_SERVICE}`, then this command again."
        )
    else:
        logger.info("The plan site is not installed as a service; nothing to remove.")
    launcher.uninstall()
    name_left_over_directories(settings=settings)


@plan_site_app.command(name=LocalSiteCommand.UPDATE_SERVICE)
def update_service() -> None:
    """
    Serve the installed service from this interpreter when it serves an older release or
    its interpreter is gone, with the settings and ``PATH`` it had.

    :raises UserServiceInstallError: If the service's controller refuses to restart it.
    :raises LocalSitePortTaken: If a server the service does not run listens on its
        port, so the service moved would find it taken.
    """
    move = ServiceMove.pending()
    if move is None:
        return
    move.carry_out()
    logger.info(
        f"moved the local site's service from "
        f"{move.installed.release or 'an unknown release'} to {move.release}, run by "
        f"{sys.executable}"
    )


@plan_site_app.command(name=LocalSiteCommand.OPEN)
def open_site(*, port: int | None = None) -> None:
    """
    Open the plan site served on this computer in the browser.

    :param port: The port it is served from, by default the installed service's.
    """
    if port is None:
        port = ServeSettings.from_installed_service().port
    webbrowser.open(LocalSiteServer.url_on_port(port=port))


if __name__ == "__main__":
    plan_site_app()
