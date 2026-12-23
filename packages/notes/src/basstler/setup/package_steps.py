"""
What a session start does for the installed package: compare its release with the
plugin's.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path

from basstler.class_property import classproperty
from basstler.credential_redaction import CredentialRedaction
from basstler.github.basstler_project import BasstlerProject, PluginManifest
from basstler.github.release_version import ReleaseVersion
from basstler.package_map import Distribution
from basstler.playbook.session_start import (
    SessionStartPhase,
    SessionStartStep,
    StepReport,
)
from basstler.plugin_root import PluginRoot
from basstler.setup.environment import SetupBasstlerVariable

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
