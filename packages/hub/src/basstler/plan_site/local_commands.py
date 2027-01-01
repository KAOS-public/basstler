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
from pathlib import Path
from typing import Annotated

from cyclopts import App, Parameter

from basstler.git.commands import GitCommandRunner
from basstler.github.basstler_project import BasstlerProject
from basstler.github.release_version import PublishedReleases, ReleaseVersion
from basstler.github.repository_option import RepositoryArguments, RepositoryOption
from basstler.package_map import Distribution
from basstler.plan_site import local_build, local_morning
from basstler.plan_site.build_progress import BuildProgressReader, LatestProgress
from basstler.plan_site.checkout_registry import CheckoutRegistry
from basstler.plan_site.desktop_launcher import (
    DesktopLauncher,
    SiteLauncher,
    StartMenuShortcut,
)
from basstler.environment import UserDirectoryVariable
from basstler.plan_site.exceptions import LocalSitePortTaken
from basstler.plan_site.local_build import LocalBuildOption, SubprocessSiteBuild
from basstler.plan_site.local_morning import MorningSiteBuild
from basstler.plan_site.local_repositories import RepositorySelection
from basstler.plan_site.local_server import LocalSiteServer
from basstler.plan_site.local_site import LocalSite
from basstler.plan_site.locations import LocalBuildLocation
from basstler.plan_site.private_day.answer_desk import AnswerDesk
from basstler.plan_site.private_day.day_chooser import RefreshedDayChooser
from basstler.plan_site.private_day.owner_day_request import OwnerDayRequest
from basstler.plan_site.private_day.private_place import PrivateDayFolder
from basstler.plan_site.release_notice import ReleaseNotice
from basstler.plan_site.release_update import ReleaseInstaller, ReleaseUpdate
from basstler.plan_site.terminal_progress import TerminalProgress
from basstler.plan_site.logon_task import LogonTaskService
from basstler.plan_site.user_service import SystemdUserService, UserService
from basstler.program_call import ProgramCall
from basstler.setup.plugin_updates import SessionPluginRecord
from basstler.standard_streams import StandardStreamHandler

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
    PRIVATE_FOLDER = "--private-folder"


@Parameter(name="*")
@dataclass(frozen=True, kw_only=True)
class ServeSettings(CheckoutRegistry):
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

    private_folder: Path | None = None
    """
    The folder with your private inputs, outside every repository.

    With it the hub page shows your own day, keeps your answers there, and Refresh makes
    the day anew.
    """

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

    def build_options(self) -> tuple[str, ...]:
        """
        :return: :meth:`selection_options` and the private folder, named so that it is
            found from any directory.
        """
        if self.private_folder is None:
            return self.selection_options()
        folder = self.private_folder.absolute().as_posix()
        return (*self.selection_options(), ServeOption.PRIVATE_FOLDER, folder)

    def command_of(self, *, module_name: str) -> tuple[str, ...]:
        """
        :param module_name: A module whose command builds the site.
        :return: That command, building for the server on :attr:`port`.
        """
        return (
            sys.executable,
            "-m",
            module_name,
            LocalBuildOption.SITE_URL,
            LocalSiteServer.url_on_port(port=self.port),
            *self.build_options(),
        )

    @property
    def site_build(self) -> SubprocessSiteBuild:
        """
        What builds the site when it is stale.
        """
        return SubprocessSiteBuild(
            command=self.command_of(module_name=local_build.__name__)
        )

    @property
    def requested_build(self) -> MorningSiteBuild | None:
        """
        What Refresh runs, ``None`` where it only builds the site.
        """
        if self.private_folder is None:
            return None
        return MorningSiteBuild(
            command=self.command_of(module_name=local_morning.__name__)
        )

    @property
    def answer_desk(self) -> AnswerDesk | None:
        """
        What takes the owner's answers, ``None`` without a private folder.
        """
        if self.private_folder is None:
            return None
        return AnswerDesk(place=PrivateDayFolder(private_folder=self.private_folder))

    @property
    def day_chooser(self) -> RefreshedDayChooser | None:
        """
        What chooses the owner's day again, ``None`` without a private folder.
        """
        if self.private_folder is None:
            return None
        return RefreshedDayChooser(
            place=PrivateDayFolder(private_folder=self.private_folder)
        )

    @property
    def daily_request(self) -> OwnerDayRequest | None:
        """
        What asks for the owner's day once a day, ``None`` without a private folder.
        """
        if self.private_folder is None:
            return None
        return OwnerDayRequest(
            place=PrivateDayFolder(private_folder=self.private_folder),
            selection=RepositorySelection(
                registry=self.registry, narrowed_to=self.repository
            ),
        )

    def local_site(
        self, *, progress_readers: tuple[BuildProgressReader, ...]
    ) -> LocalSite:
        """
        :param progress_readers: Who follows how far its builds are.
        :return: The site to serve.
        """
        requested_build = self.requested_build
        return LocalSite(
            site_build=replace(self.site_build, progress_readers=progress_readers),
            requested_build=(
                None
                if requested_build is None
                else replace(requested_build, progress_readers=progress_readers)
            ),
            daily_request=self.daily_request,
            directory=self.builds_directory(),
            stale_after=timedelta(minutes=self.stale_after_minutes),
        )

    def local_server(
        self,
        *,
        terminal_progress: BuildProgressReader,
        notice: ReleaseNotice | None,
        update: ReleaseUpdate | None,
    ) -> LocalSiteServer:
        """
        :param terminal_progress: What shows in the terminal how far a build is.
        :param notice: What tells of a newer release.
        :param update: What installs one.
        :return: What serves :meth:`local_site`, whose pages show how far a build is.
        """
        latest_progress = LatestProgress()
        return LocalSiteServer(
            site=self.local_site(progress_readers=(latest_progress, terminal_progress)),
            latest_progress=latest_progress,
            port=self.port,
            release_notice=notice,
            release_update=update,
            answer_desk=self.answer_desk,
            day_chooser=self.day_chooser,
        )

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
                *self.build_options(),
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
                "the repositories their hub file lists and without the ranking of what "
                "to work on next. Start this command again once the notes can be read, "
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

    A stale site is rebuilt when viewed. Refresh rebuilds at once, and with a private
    folder makes the day; the installed service's Update button updates it.

    :param settings: How to serve it; :class:`ServeSettings`' defaults when none is
        given.
    :raises LocalSitePortTaken: If another server listens on its port.
    """
    settings = (settings or ServeSettings()).add_reachable_checkout_registry()
    if LocalSiteServer.port_is_taken(port=settings.port):
        raise LocalSitePortTaken(port=settings.port)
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
    with (
        TerminalProgress.for_stream(stream=sys.stdout) as terminal_progress,
        settings.local_server(
            terminal_progress=terminal_progress, notice=notice, update=update
        ) as server,
    ):
        logger.info(f"The plan site is served at {server.url}")
        server.site.start()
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
