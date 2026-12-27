"""
Tests for
:meth:`basstler.github.basstler_project.BasstlerProject.branch_or_tag_matching`:

what a workflow runs to match the plugin a session runs.
"""

from __future__ import annotations

import json
from pathlib import Path

from basstler.github.basstler_project import BasstlerProject
from basstler.github.locations import ReleaseRepositoryLocation
from basstler.github.release_version import ReleaseVersion
from basstler.plugin_root import PluginRoot
from basstler.text_file import TextFile
from basstler_testing.constants.paths import RepositoryLocation


def plugin_with_manifest(directory: Path, **manifest: str) -> PluginRoot:
    """
    :param directory: Where to put the plugin, outside any checkout.
    :param manifest: What its manifest says.
    :return: The plugin.
    """
    path = directory / ReleaseRepositoryLocation.PLUGIN_MANIFEST.path_in_plugin
    path.parent.mkdir(parents=True)
    TextFile(path=path).write(text=json.dumps(manifest))
    return PluginRoot(directory=directory)


def test_a_released_plugin_is_matched_by_its_release_s_tag(tmp_path: Path):
    """
    A workflow replaying for the session has to run the same package.
    """
    release = ReleaseVersion(major=1, minor=2, patch=3)
    plugin = plugin_with_manifest(tmp_path, name="basstler", version=str(release))

    assert BasstlerProject.branch_or_tag_matching(plugin=plugin) == release.tag


def test_a_checkout_s_plugin_is_matched_by_the_default_branch():
    """
    The source tree's manifest names no release.
    """
    plugin = PluginRoot(directory=RepositoryLocation.PLUGIN.value)

    assert BasstlerProject.branch_or_tag_matching(plugin=plugin) == (
        BasstlerProject.default_branch.name
    )


def test_a_plugin_naming_no_release_outside_a_checkout_is_matched_by_nothing(
    tmp_path: Path,
):
    """
    Nothing is guessed in the place of a release.
    """
    plugin = plugin_with_manifest(tmp_path, name="basstler")

    assert BasstlerProject.branch_or_tag_matching(plugin=plugin) is None
