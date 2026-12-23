"""
What a session start does for the installed package: see whether anything it requires is
missing, compare its release with the plugin's, and remove the environments no project
uses any more.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path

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
        return StepReport(line=f"already installed in {environment.as_posix()}")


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
            return StepReport(
                line="plugin and package both run from the checkout "
                f"{plugin.source_checkout.as_posix()}"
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
        :return: What to install the package of that release from, without any credential
            its repository's address holds.
        """
        repository = (
            SetupBasstlerVariable.REPOSITORY_URL.read()
            or BasstlerProject.repository.url
        )
        return CredentialRedaction.from_environment().redacted(
            text=f"{Distribution.META_PACKAGE} @ git+{repository}@{tag}"
        )


# %% the environments


@dataclass(frozen=True, kw_only=True)
class AbandonedEnvironmentRemoval(ChangingStep):
    """
    Removes the package environments of projects that are gone.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        return SessionStartPhase.UPDATE

    @classproperty
    def summary_label(cls) -> str:
        return "environments"

    def prepare(self, *, project_root: Path) -> Callable[[], StepReport]:
        abandoned = tuple(
            environment
            for environment in PackageEnvironment.all_in(
                home=BasstlerHome.from_current_user()
            )
            if environment.is_abandoned()
        )
        return lambda: self.remove(environments=abandoned)

    def remove(self, *, environments: tuple[PackageEnvironment, ...]) -> StepReport:
        """
        :param environments: The environments to remove.
        :return: The row naming each.
        """
        for environment in environments:
            environment.remove()
        return self.row_of(
            removed=tuple(environment.directory for environment in environments)
        )

    @staticmethod
    def row_of(*, removed: tuple[Path, ...]) -> StepReport:
        """
        :param removed: The directories of the environments that were removed.
        :return: The row naming each.
        """
        if not removed:
            return StepReport(line="none removed")
        directories = " ".join(directory.as_posix() for directory in removed)
        return StepReport(line=f"removed {directories} - their projects are gone")
