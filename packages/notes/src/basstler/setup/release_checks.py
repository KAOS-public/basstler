"""
The setup checks of the releases the session runs: its plugin's and its package's.
"""

from __future__ import annotations

from dataclasses import dataclass
from importlib.metadata import distributions

from basstler.class_property import classproperty
from basstler.credential_redaction import CredentialRedaction
from basstler.github.release_version import ReleaseVersion
from basstler.package_map import Distribution
from basstler.setup.checks import SetupCheck
from basstler.setup.plugin_updates import PluginInstallation
from basstler.setup.report import (
    CheckResult,
    CheckStatus,
    InspectedClone,
    SetupCheckName,
)
from basstler.setup.running_releases import RunningReleases
from basstler.shell_configuration import ShellConfigurationFunction

# %% what the session runs


@dataclass(frozen=True, kw_only=True)
class BasstlerVersionCheck(SetupCheck):
    """
    The plugin and the package its hooks call are one release.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.BASSTLER_VERSION

    def result(self, *, clone: InspectedClone) -> CheckResult:
        package = next(iter(distributions(name=Distribution.META_PACKAGE)), None)
        if package is None:
            return CheckResult(
                status=CheckStatus.INFORMATIONAL,
                detail="the installed package's version could not be read - see "
                f"{SetupCheckName.PACKAGE_DEPENDENCIES}",
            )
        plugin = clone.plugin_root
        releases = RunningReleases.from_plugin(
            plugin=plugin, package_version=package.version
        )
        if releases.source_checkout is not None:
            return CheckResult(
                status=CheckStatus.INFORMATIONAL,
                detail=f"basstler {package.version} (run from the checkout "
                f"{releases.source_checkout.as_posix()})"
                f"{self.latest_release_note(version=package.version, clone=clone)}",
            )
        if releases.plugin_version is None:
            return CheckResult(
                status=CheckStatus.MISMATCHED,
                detail=f"the plugin at {plugin.directory.as_posix()} names no release, "
                f"so nothing pins basstler {package.version} to it - reinstall the "
                "plugin from the marketplace",
            )
        if not releases.are_one_release:
            install = ShellConfigurationFunction.PRINT_BASSTLER_INSTALL_COMMAND.run(
                project_root=clone.project_root
            )
            install.check_returncode()
            return CheckResult(
                status=CheckStatus.MISMATCHED,
                detail=f"the plugin at {plugin.directory.as_posix()} is "
                f"{releases.plugin_tag} but the package is "
                f"basstler {package.version} - start a new session, or run: "
                f"{install.stdout.strip()}",
            )
        return CheckResult(
            status=CheckStatus.OK,
            detail=f"basstler {package.version}, the plugin's own release"
            f"{self.latest_release_note(version=package.version, clone=clone)}",
        )

    @staticmethod
    def latest_release_note(*, version: str, clone: InspectedClone) -> str:
        """
        :param version: The installed package's version.
        :param clone: The clone the session runs in.
        :return: How the version stands against basstler's latest release, to follow it
            in the detail.
        """
        published = PluginInstallation.from_session(
            plugin_root=clone.plugin_root.directory, project_root=clone.project_root
        ).published_releases()
        latest = published.latest_if_reachable()
        if latest is None:
            address = CredentialRedaction.from_environment().redacted(
                text=published.remote
            )
            return f"; the latest release could not be read from {address}"
        if str(latest) == version:
            return ", the latest release"
        return f"; the latest release is {latest.tag}"


@dataclass(frozen=True, kw_only=True)
class PluginUpdatesCheck(SetupCheck):
    """
    Claude Code updates the plugin by itself.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.PLUGIN_UPDATES

    def result(self, *, clone: InspectedClone) -> CheckResult:
        installation = PluginInstallation.from_session(
            plugin_root=clone.plugin_root.directory, project_root=clone.project_root
        )
        return installation.update_status(
            running=ReleaseVersion.installed(distribution=Distribution.NOTES),
            latest=installation.published_releases().latest_if_reachable(),
        )
