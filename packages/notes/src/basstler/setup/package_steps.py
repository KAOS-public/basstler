"""
What a session start does for the installed package: see whether anything it requires is
missing, compare its release with the plugin's, and remove the environments no project
uses any more.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Mapping
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from types import MappingProxyType

from basstler.class_property import classproperty
from basstler.credential_redaction import CredentialRedaction
from basstler.github.basstler_project import BasstlerProject, PluginManifest
from basstler.github.release_version import ReleaseVersion
from basstler.locations import BasstlerVariable
from basstler.package_map import Distribution
from basstler.playbook.session_start import (
    ChangingStep,
    SessionStartPhase,
    SessionStartStep,
    StepReport,
    SummaryRow,
)
from basstler.plugin_root import PluginRoot
from basstler.setup.basstler_home import BasstlerHome
from basstler.setup.dependencies import RequirementSource
from basstler.setup.environment import SetupBasstlerVariable
from basstler.setup.package_environment import PackageEnvironment

# %% the dependencies


@dataclass(frozen=True, kw_only=True)
class InstalledDependencies(SessionStartStep):
    """
    Says that the package's environment has everything the package requires, and nothing
    where it does not, which the session-start hook then installs.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        return SessionStartPhase.CHECK

    @classproperty
    def summary_label(cls) -> str:
        return "dependencies"

    @classproperty
    def outlasts_deadline(cls) -> bool:
        """
        :attr:`SessionStartStep.outlasts_deadline`, as it reads only this computer.
        """
        return True

    def run(self, *, project_root: Path) -> StepReport | None:
        if RequirementSource.from_this_package().missing():
            return None
        environment = Path(BasstlerVariable.ENVIRONMENT_DIRECTORY.read() or sys.prefix)
        shown_environment = StepReport.printable(text=environment.as_posix())
        return StepReport(line=f"already installed in {shown_environment}")


# %% the release


@dataclass(frozen=True, kw_only=True)
class ReleaseComparison(SessionStartStep):
    """
    Says whether the plugin's hooks and the package they call are one release, which an
    install that failed leaves them not to be.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        return SessionStartPhase.CHECK

    @classproperty
    def summary_label(cls) -> str:
        return "release"

    @classproperty
    def outlasts_deadline(cls) -> bool:
        """
        :attr:`SessionStartStep.outlasts_deadline`, as it reads only this computer.
        """
        return True

    def run(self, *, project_root: Path) -> StepReport:
        package_version = version(Distribution.META_PACKAGE)
        plugin = PluginRoot.locate(environment=os.environ)
        if plugin.source_checkout is not None:
            checkout = StepReport.printable(text=plugin.source_checkout.as_posix())
            return StepReport(
                line=f"plugin and package both run from the checkout {checkout}"
            )
        plugin_version = PluginManifest.from_plugin(plugin=plugin).version
        if not plugin_version:
            return StepReport(
                line=f"the plugin names no release, so nothing pins package "
                f"{package_version} to it - reinstall the plugin from the marketplace"
            )
        plugin_tag = f"{ReleaseVersion.tag_prefix}{plugin_version}"
        if plugin_version == package_version:
            return StepReport(line=f"plugin and package both at {plugin_tag}")
        return StepReport(
            line=f"the plugin is {plugin_tag} but the package is {package_version} - "
            "its hooks may pass what this package does not accept; start a new session, "
            f"or install '{self.requirement_at(tag=plugin_tag)}'"
        )

    @staticmethod
    def requirement_at(*, tag: str) -> str:
        """
        :param tag: The tag of a release.
        :return: What to install the package of that release from, as a row may show it:
            printable, and without any credential its repository's address holds.
        """
        repository = (
            SetupBasstlerVariable.REPOSITORY_URL.read()
            or BasstlerProject.repository.url
        )
        requirement = CredentialRedaction.from_environment().redacted(
            text=f"{Distribution.META_PACKAGE} @ git+{repository}@{tag}"
        )
        return StepReport.printable(text=requirement)


# %% the environments


@dataclass(frozen=True, kw_only=True)
class EnvironmentAttempt:
    """
    What came of one action on one package environment.
    """

    environment: PackageEnvironment
    """
    The environment.
    """

    answer: Future[bool]
    """
    The action's answer, or what it raised.
    """

    @classmethod
    def for_each(
        cls,
        *,
        environments: tuple[PackageEnvironment, ...],
        action: Callable[[PackageEnvironment], bool],
    ) -> tuple[EnvironmentAttempt, ...]:
        """
        Act on one environment after another, whatever came of those before.

        :param environments: The environments.
        :param action: The action.
        :return: What came of each, in the same order.
        """
        with ThreadPoolExecutor(max_workers=1) as executor:
            return tuple(
                cls(
                    environment=environment,
                    answer=executor.submit(action, environment),
                )
                for environment in environments
            )

    @property
    def succeeded(self) -> bool:
        """
        Whether the action answered yes.
        """
        return self.answer.exception() is None and self.answer.result()

    @property
    def failure(self) -> BaseException | None:
        """
        What the action raised; not so for an environment that was gone by then, which
        another session start may have removed.
        """
        error = self.answer.exception()
        return None if isinstance(error, FileNotFoundError) else error


@dataclass(frozen=True, kw_only=True)
class AbandonedEnvironmentRemoval(ChangingStep):
    """
    Removes the package environments of projects that are gone; where a playbook leaves
    it out, nothing else does.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        return SessionStartPhase.UPDATE

    @classproperty
    def summary_label(cls) -> str:
        return "environments"

    def prepare(self, *, project_root: Path) -> Callable[[], StepReport]:
        looks = EnvironmentAttempt.for_each(
            environments=PackageEnvironment.all_in(
                home=BasstlerHome.from_current_user()
            ),
            action=PackageEnvironment.is_abandoned,
        )
        return lambda: self.remove(looks=looks)

    def remove(self, *, looks: tuple[EnvironmentAttempt, ...]) -> StepReport:
        """
        :param looks: Whether each environment is abandoned.
        :return: The row naming each removed one, and each that could not be looked at
            or removed.
        """
        removals = EnvironmentAttempt.for_each(
            environments=tuple(look.environment for look in looks if look.succeeded),
            action=PackageEnvironment.remove_if_abandoned,
        )
        return self.row_of(
            removed=tuple(
                removal.environment.directory
                for removal in removals
                if removal.succeeded
            ),
            not_removed={
                attempt.environment.directory: attempt.failure
                for attempt in (*looks, *removals)
                if attempt.failure is not None
            },
        )

    @staticmethod
    def row_of(
        *,
        removed: tuple[Path, ...],
        not_removed: Mapping[Path, BaseException] = MappingProxyType({}),
    ) -> StepReport:
        """
        :param removed: The directories of the environments that were removed.
        :param not_removed: Those that could not be looked at or removed, and why.
        :return: The row naming each.
        """
        directories = " ".join(directory.as_posix() for directory in removed)
        line = (
            f"removed {directories} - their projects are gone"
            if removed
            else "none removed"
        )
        failures = ", ".join(
            f"{directory.as_posix()} ({SummaryRow.reason_of(error=error)})"
            for directory, error in not_removed.items()
        )
        return StepReport(
            line=StepReport.printable(
                text=f"{line}; not removed: {failures}" if failures else line
            )
        )
