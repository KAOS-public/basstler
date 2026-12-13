"""
Updating the locally served plan site to a newer basstler release from its own page.
"""

from __future__ import annotations

import os
import shutil
import sys
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum, auto
from pathlib import Path

from basstler.environment import UserDirectoryVariable
from basstler.github.release_version import ReleaseVersion
from basstler.package_map import Distribution
from basstler.plan_site.environment import SiteBasstlerVariable
from basstler.plan_site.locations import (
    BasstlerHomeLocation,
    EnvironmentInterpreterLocation,
)
from basstler.plan_site.user_service import UserService
from basstler.program_call import ProgramCall

# %% the words of the calls


class UvWord(StrEnum):
    """
    The words ``uv`` is called with to make the service's environment and install into
    it.
    """

    PROGRAM = "uv"
    VIRTUAL_ENVIRONMENT = "venv"
    ALLOW_EXISTING = "--allow-existing"
    PYTHON = "--python"
    PIP = "pip"
    INSTALL = "install"


class PluginUpdateCommand(StrEnum):
    """
    The commands that update the basstler plugin, which Claude Code owns, in a terminal
    where ``claude`` is on ``PATH``.
    """

    MARKETPLACE = "claude plugin marketplace update basstler"
    """
    Read the marketplace's newest release.
    """

    PLUGIN = "claude plugin update basstler@basstler"
    """
    Install that release of the plugin.
    """


# %% the service's own environment


@dataclass(frozen=True)
class ServiceEnvironment:
    """
    The Python environment the local site's service runs, which no project's sessions
    install into.
    """

    directory: Path
    """
    The environment's directory.
    """

    @staticmethod
    def basstler_home(environment: Mapping[str, str]) -> Path:
        """
        :param environment: The environment that may name basstler's home directory.
        :return: Where basstler keeps what it installs for the user.
        """
        named = environment.get(SiteBasstlerVariable.HOME)
        if named:
            return Path(named)
        return (
            UserDirectoryVariable.DATA_HOME.directory(environment)
            / BasstlerHomeLocation.HOME_UNDER_DATA
        )

    @classmethod
    def for_current_user(
        cls, environment: Mapping[str, str] = os.environ
    ) -> ServiceEnvironment:
        """
        :param environment: The environment naming the user's directories.
        :return: The service's environment of the user running this.
        """
        return cls(
            cls.basstler_home(environment) / BasstlerHomeLocation.SERVICE_ENVIRONMENT
        )

    @property
    def interpreter(self) -> Path:
        """
        The environment's interpreter, where the platform's environments keep it.
        """
        if sys.platform == "win32":
            return self.directory / EnvironmentInterpreterLocation.WINDOWS
        return self.directory / EnvironmentInterpreterLocation.POSIX


# %% installing a release and moving the service onto it


@dataclass(frozen=True)
class ReleaseInstaller:
    """
    Installs a basstler release into the service's environment with ``uv``, then moves
    the service onto it.
    """

    service: UserService
    """
    The installed service serving the site.
    """

    uv: Path
    """
    The ``uv`` that makes the environment and installs into it.
    """

    environment: ServiceEnvironment
    """
    The environment the release is installed into.
    """

    move_arguments: tuple[str, ...]
    """
    What the environment's interpreter is started with to move the service onto the
    release installed there.
    """

    @staticmethod
    def find_uv(environment: Mapping[str, str] = os.environ) -> Path | None:
        """
        :param environment: The environment naming the user's directories.
        :return: The ``uv`` on ``PATH``, else the one basstler installed, ``None`` when
            there is neither.
        """
        installed = (
            ServiceEnvironment.basstler_home(environment)
            / BasstlerHomeLocation.INSTALLED_UV
        )
        found = shutil.which(UvWord.PROGRAM) or shutil.which(
            UvWord.PROGRAM, path=str(installed)
        )
        return None if found is None else Path(found)

    @classmethod
    def for_running_service(
        cls,
        service: UserService | None,
        move_arguments: tuple[str, ...],
        environment: Mapping[str, str] = os.environ,
    ) -> ReleaseInstaller | None:
        """
        :param service: The service installed for the user, ``None`` when none is.
        :param move_arguments: See :attr:`move_arguments`.
        :param environment: The environment naming the user's directories.
        :return: The installer of the service this process runs as, ``None`` when this
            process is no installed service or no ``uv`` is found.
        """
        if service is None or Path(service.command.program) != Path(sys.executable):
            return None
        uv = cls.find_uv(environment)
        if uv is None:
            return None
        return cls(
            service,
            uv,
            ServiceEnvironment.for_current_user(environment),
            move_arguments,
        )

    def installing_steps(self, release: ReleaseVersion) -> tuple[ProgramCall, ...]:
        """
        :param release: The release to install.
        :return: The calls that, in order, make the environment where it is missing
            and install *release* into it.
        """
        interpreter = str(self.environment.interpreter)
        return (
            ProgramCall(
                str(self.uv),
                (
                    UvWord.VIRTUAL_ENVIRONMENT,
                    UvWord.ALLOW_EXISTING,
                    UvWord.PYTHON,
                    sys.executable,
                    str(self.environment.directory),
                ),
            ),
            ProgramCall(
                str(self.uv),
                (
                    UvWord.PIP,
                    UvWord.INSTALL,
                    UvWord.PYTHON,
                    interpreter,
                    f"{Distribution.META_PACKAGE}=={release}",
                ),
            ),
        )

    def moving_call(self) -> ProgramCall:
        """
        :return: The call that moves the service onto the environment's release, and
            outlives the service it restarts.
        """
        return self.service.call_outliving_service(
            ProgramCall(str(self.environment.interpreter), self.move_arguments)
        )

    def steps(self, release: ReleaseVersion) -> tuple[ProgramCall, ...]:
        """
        :param release: The release to update to.
        :return: Every call of the update, in the order they run.
        """
        return (*self.installing_steps(release), self.moving_call())


# %% the update's progress


class UpdateState(StrEnum):
    """
    How far an update the page asked for has come.
    """

    IDLE = auto()
    """
    No update was asked for.
    """

    INSTALLING = auto()
    """
    The release is being installed.
    """

    RESTARTING = auto()
    """
    The release is installed and the service restarts onto it.
    """

    FAILED = auto()
    """
    A step of the update failed.
    """


@dataclass
class ReleaseUpdate:
    """
    The update to a newer release the site's page asked for, carried out in the
    background.
    """

    installer: ReleaseInstaller
    """
    What installs the release and moves the service onto it.
    """

    start_installing: Callable[[Callable[[], None]], None] = field(
        default_factory=lambda: ReleaseUpdate.start_in_a_thread
    )
    """
    Starts the update without waiting for it to finish.
    """

    state: UpdateState = field(default=UpdateState.IDLE, init=False)
    """
    How far the update has come.
    """

    release: ReleaseVersion | None = field(default=None, init=False)
    """
    The release updated to, ``None`` before an update was asked for.
    """

    failure: str | None = field(default=None, init=False)
    """
    What the failed step said, ``None`` unless :attr:`state` is
    :attr:`UpdateState.FAILED`.
    """

    state_lock: threading.Lock = field(default_factory=threading.Lock, init=False)
    """
    Held while deciding whether to start, so two posts start one update.
    """

    @staticmethod
    def start_in_a_thread(update: Callable[[], None]) -> None:
        """
        Run *update* on a thread of its own, which never keeps the process alive.
        """
        threading.Thread(target=update, daemon=True).start()

    @property
    def is_running(self) -> bool:
        """
        Whether an update was started and has neither failed nor restarted the service.
        """
        return self.state in (UpdateState.INSTALLING, UpdateState.RESTARTING)

    def start(self, release: ReleaseVersion) -> None:
        """
        Update to *release* in the background, unless an update is running already.
        """
        with self.state_lock:
            if self.is_running:
                return
            self.state = UpdateState.INSTALLING
            self.release = release
            self.failure = None
        self.start_installing(lambda: self.update(release))

    def update(self, release: ReleaseVersion) -> None:
        """
        Run every step of the update to *release*, stopping at the first that fails.
        """
        for step in self.installer.steps(release):
            answer = step.run()
            if answer.returncode != 0:
                self.failure = (answer.stderr or answer.stdout).strip()
                self.state = UpdateState.FAILED
                return
        self.state = UpdateState.RESTARTING
