"""
basstler's own project, as the workflows, links and tokens it sets up name it.
"""

from __future__ import annotations

import functools
import importlib.metadata
import json
from dataclasses import dataclass
from enum import StrEnum

from basstler.class_property import classproperty
from basstler.git.branch import Branch
from basstler.github.exceptions import BasstlerSourceUnknown
from basstler.github.locations import ReleaseRepositoryLocation
from basstler.github.release_version import ReleaseVersion
from basstler.github.repository import Repository
from basstler.json_model import ValidatedJSONModel
from basstler.locations import PackageLocation
from basstler.package_map import Distribution
from basstler.plugin_root import PluginRoot
from basstler.text_file import TextFile

# %% the package metadata


class ProjectUrlLabel(StrEnum):
    """
    The labels of the ``Project-URL`` entries ``pyproject.toml`` declares.
    """

    SOURCE = "Source"
    """
    The repository basstler is developed in.
    """


# %% the plugin's manifest


class PluginManifest(ValidatedJSONModel):
    """
    The part of the plugin's ``plugin.json`` that says which release it is.
    """

    version: str | None = None
    """
    The plugin's release, ``None`` where the manifest names none, as the source tree's.
    """

    @classmethod
    def from_plugin(cls, *, plugin: PluginRoot) -> PluginManifest:
        """
        :param plugin: The plugin whose manifest to read.
        :return: Its manifest, naming no release where the plugin has none.
        """
        path = (
            plugin.directory / ReleaseRepositoryLocation.PLUGIN_MANIFEST.path_in_plugin
        )
        if not path.is_file():
            return cls()
        return cls.from_json(data=json.loads(TextFile(path=path).read()))


# %% the project


class BasstlerWorkflowInput(StrEnum):
    """
    The inputs every one of basstler's reusable workflows takes.
    """

    BRANCH_OR_TAG = "basstler_branch_or_tag"
    """
    The basstler branch or release tag the workflow installs and runs.
    """


@dataclass(frozen=True, kw_only=True)
class BasstlerProject:
    """
    Where basstler is developed and released.
    """

    @classproperty
    def name(cls) -> str:
        """
        The package's name, which also names the tokens and commands it sets up.
        """
        return PackageLocation.DIRECTORY.name

    @classproperty
    def repository(cls) -> Repository:
        """
        The repository basstler is developed in, whose reusable workflows users' callers
        run.
        """
        return cls._source_repository(distribution=Distribution.GITHUB)

    @classproperty
    def default_branch(cls) -> Branch[Repository]:
        """
        The branch of :attr:`repository` that holds what is developed next.
        """
        return Branch(repository=cls.repository, name="main")

    @classmethod
    def branch_or_tag_matching(cls, *, plugin: PluginRoot) -> str | None:
        """
        :param plugin: The plugin a session runs.
        :return: The branch or release tag a workflow runs to match the session's
            package: the plugin's release, or the default branch in a source checkout.
            ``None`` for any other plugin naming no release.
        """
        release = PluginManifest.from_plugin(plugin=plugin).version
        if release:
            return ReleaseVersion.parse(text=release).tag
        return cls.default_branch.name if plugin.source_checkout else None

    @staticmethod
    @functools.cache
    def _source_repository(*, distribution: Distribution) -> Repository:
        """
        :param distribution: The installed distribution whose metadata is read.
        :return: The repository its ``Project-URL`` labels as the source.
        :raises BasstlerSourceUnknown: If the metadata names no source.
        """
        entries = importlib.metadata.metadata(distribution).get_all("Project-URL", [])
        for entry in entries:
            label, _, url = entry.partition(", ")
            if label == ProjectUrlLabel.SOURCE:
                return Repository.from_remote_url(url=url)
        raise BasstlerSourceUnknown(
            distribution=distribution, project_urls=tuple(entries)
        )
