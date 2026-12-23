"""
Which releases a session runs: its plugin's and its package's.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from basstler.github.basstler_project import PluginManifest
from basstler.github.release_version import ReleaseVersion
from basstler.plugin_root import PluginRoot


@dataclass(frozen=True, kw_only=True)
class RunningReleases:
    """
    The release of the plugin and of the package its hooks call.
    """

    package_version: str
    """
    The installed package's version.
    """

    plugin_version: str | None
    """
    The version the plugin names, ``None`` where it names none.
    """

    source_checkout: Path | None
    """
    The checkout both run from, ``None`` for an installed plugin.
    """

    @classmethod
    def from_plugin(
        cls, *, plugin: PluginRoot, package_version: str
    ) -> RunningReleases:
        """
        :param plugin: The plugin the session runs.
        :param package_version: The installed package's version.
        :return: The plugin's release beside the package's.
        """
        return cls(
            package_version=package_version,
            plugin_version=PluginManifest.from_plugin(plugin=plugin).version or None,
            source_checkout=plugin.source_checkout,
        )

    @property
    def are_one_release(self) -> bool:
        """
        Whether the plugin names the package's version.
        """
        return self.plugin_version == self.package_version

    @property
    def plugin_tag(self) -> str:
        """
        The tag of the release the plugin names.
        """
        return f"{ReleaseVersion.tag_prefix}{self.plugin_version}"
