"""
Whether the running basstler plugin updates itself, and whether a newer release is out.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum, auto
from pathlib import Path
from typing import Annotated

from cyclopts import App
from pydantic import Field, TypeAdapter

from basstler.git.commands import GitCommandRunner
from basstler.github.basstler_project import BasstlerProject
from basstler.github.release_version import ReleaseVersion, SharedPublishedReleases
from basstler.json_model import ValidatedJSONModel
from basstler.locations import (
    ClaudeCodeStateLocation,
    ClaudeCodeVariable,
    ProjectLocation,
)
from basstler.package_map import Distribution
from basstler.plugin_root import PluginRoot
from basstler.setup.basstler_home import BasstlerHome
from basstler.setup.environment import SetupBasstlerVariable
from basstler.setup.locations import BasstlerHomeFile
from basstler.setup.report import CheckResult, CheckStatus
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

# %% what Claude Code records


class MarketplaceEntry(ValidatedJSONModel):
    """
    One marketplace, as Claude Code records it or a settings file declares it.
    """

    auto_update: Annotated[bool, Field(alias="autoUpdate")] = False
    """
    Whether Claude Code updates the marketplace's plugins when a session starts.
    """


class MarketplaceSettings(ValidatedJSONModel):
    """
    The marketplaces one settings file declares.
    """

    marketplaces: Annotated[
        dict[str, MarketplaceEntry], Field(alias="extraKnownMarketplaces")
    ] = field(default_factory=dict)
    """
    Each marketplace, by the name plugins are installed from it under.
    """


# %% where the plugin comes from


class PluginSource(StrEnum):
    """
    Where the plugin sessions run comes from, which decides how it is updated.
    """

    MARKETPLACE = auto()
    """
    Installed from a marketplace, which ``/plugin`` updates.
    """

    ACCOUNT_COPY = auto()
    """
    The copy synced from the claude.ai account, which changes when the account's or its
    organization's catalog is republished.
    """

    CLOUD = auto()
    """
    A cloud session's, which the claude.ai account or its organization installs.
    """

    CHECKOUT = auto()
    """
    Run from a basstler source checkout, which a pull updates.
    """

    DIRECTORY = auto()
    """
    Run from a directory nothing updates.
    """


class SessionPluginRecord(ValidatedJSONModel):
    """
    The release and source of the plugin the last session started with, kept for what
    runs without a session, such as the local site.
    """

    source: PluginSource
    """
    Where the plugin comes from.
    """

    release: ReleaseVersion | None = None
    """
    The plugin's release, ``None`` for a plugin that is no release.
    """

    @staticmethod
    def path_for_current_user(*, environment: Mapping[str, str] = os.environ) -> Path:
        """
        :param environment: The environment that may name basstler's home directory.
        :return: Where the record is kept.
        """
        return (
            BasstlerHome.from_current_user(environment=environment).directory
            / BasstlerHomeFile.SESSION_PLUGIN
        )

    @classmethod
    def read(cls, *, path: Path) -> SessionPluginRecord | None:
        """
        :param path: Where a record is kept.
        :return: The record, ``None`` when no session wrote one.
        """
        if not path.is_file():
            return None
        return cls.from_json(data=json.loads(TextFile(path=path).read()))

    def write(self, *, path: Path) -> None:
        """
        :param path: Where to keep the record, replacing the one there.
        """
        path.parent.mkdir(parents=True, exist_ok=True)
        TextFile(path=path).write(text=json.dumps(self.to_json()))


# %% the running plugin


@dataclass(frozen=True, kw_only=True)
class PluginInstallation:
    """
    Where the running plugin was installed from, and whether Claude Code updates it.
    """

    plugin_root: Path
    """
    The running plugin's directory.
    """

    state_directory: Path
    """
    Where Claude Code keeps its state.
    """

    project_root: Path
    """
    The project the session runs in, whose settings may declare marketplaces too.
    """

    in_cloud_session: bool = False
    """
    Whether the session runs in the cloud, whose plugins the claude.ai account or its
    organization installs, beyond the reach of ``/plugin``'s settings.
    """

    @classmethod
    def from_session(
        cls, *, plugin_root: Path, project_root: Path
    ) -> PluginInstallation:
        """
        :param plugin_root: The running plugin's directory.
        :param project_root: The project the session runs in.
        :return: The plugin as the session running this was started with it.
        """
        return cls(
            plugin_root=plugin_root,
            state_directory=ClaudeCodeStateLocation.state_directory(),
            project_root=project_root,
            in_cloud_session=ClaudeCodeVariable.REMOTE.is_true(),
        )

    @property
    def marketplace(self) -> str | None:
        """
        The marketplace the plugin was installed from, ``None`` when it was not.
        """
        cache = self.state_directory / ClaudeCodeStateLocation.PLUGIN_CACHE
        if not self.plugin_root.resolve().is_relative_to(cache.resolve()):
            return None
        return self.plugin_root.resolve().relative_to(cache.resolve()).parts[0]

    @property
    def is_account_copy(self) -> bool:
        """
        Whether the plugin is the copy synced from the user's claude.ai account.
        """
        synced = self.state_directory / ClaudeCodeStateLocation.SYNCED_PLUGINS
        return self.plugin_root.resolve().is_relative_to(synced.resolve())

    @property
    def source(self) -> PluginSource:
        """
        Where the plugin comes from.
        """
        if self.in_cloud_session:
            return PluginSource.CLOUD
        if self.marketplace is not None:
            return PluginSource.MARKETPLACE
        if self.is_account_copy:
            return PluginSource.ACCOUNT_COPY
        if PluginRoot(directory=self.plugin_root).source_checkout is not None:
            return PluginSource.CHECKOUT
        return PluginSource.DIRECTORY

    def updates_itself(self, *, marketplace: str) -> bool:
        """
        :param marketplace: The marketplace the plugin was installed from.
        :return: Whether Claude Code's record or any settings file turns its updates on.
        """
        recorded = self.state_directory / ClaudeCodeStateLocation.KNOWN_MARKETPLACES
        known = (
            TypeAdapter(dict[str, MarketplaceEntry]).validate_python(
                json.loads(TextFile(path=recorded).read())
            )
            if recorded.is_file()
            else {}
        )
        settings_files = (
            self.state_directory / ClaudeCodeStateLocation.USER_SETTINGS,
            self.project_root / ProjectLocation.PROJECT_SETTINGS,
            self.project_root / ProjectLocation.LOCAL_PROJECT_SETTINGS,
        )
        declared = [
            MarketplaceSettings.from_json(data=json.loads(TextFile(path=path).read()))
            for path in settings_files
            if path.is_file()
        ]
        entries = [
            known.get(marketplace),
            *(settings.marketplaces.get(marketplace) for settings in declared),
        ]
        return any(entry.auto_update for entry in entries if entry is not None)

    def published_releases(self) -> SharedPublishedReleases:
        """
        :return: The releases of the repository the plugin's package comes from.
        """
        return SharedPublishedReleases(
            git=GitCommandRunner.build_with_network_timeout(
                working_directory=self.project_root
            ),
            remote=SetupBasstlerVariable.REPOSITORY_URL.read()
            or BasstlerProject.repository.clone_url,
        )

    def record(self, *, running: ReleaseVersion | None) -> None:
        """
        Keep the plugin's release and source as the user's :class:`SessionPluginRecord`.

        :param running: The release this session runs, ``None`` for no release.
        """
        SessionPluginRecord(source=self.source, release=running).write(
            path=SessionPluginRecord.path_for_current_user()
        )

    def update_status(
        self, *, running: ReleaseVersion | None, latest: ReleaseVersion | None
    ) -> CheckResult:
        """
        :param running: The release this session runs, ``None`` for no release.
        :param latest: basstler's latest release, ``None`` when it could not be read.
        :return: Whether the plugin updates itself, and how to make it.
        """
        newer = (
            f"; basstler {latest} is out, this session runs {running}"
            if running is not None and latest is not None and running < latest
            else ""
        )
        if self.in_cloud_session:
            return CheckResult(
                status=CheckStatus.INFORMATIONAL,
                detail="a cloud session runs the plugin the claude.ai account or its "
                f"organization installed, which updates with that marketplace{newer}",
            )
        marketplace = self.marketplace
        if marketplace is not None and self.updates_itself(marketplace=marketplace):
            return CheckResult(
                status=CheckStatus.OK,
                detail=f"Claude Code updates it from the marketplace '{marketplace}' when a "
                f"session starts{newer}",
            )
        if marketplace is not None:
            return CheckResult(
                status=CheckStatus.NEEDS_SETUP,
                detail=f"it does not update itself{newer} - in /plugin, open Marketplaces, "
                f"choose '{marketplace}' and select Enable auto-update",
            )
        if self.is_account_copy:
            return CheckResult(
                status=CheckStatus.INFORMATIONAL,
                detail="this session runs the copy synced from your claude.ai account, which "
                f"changes only when that account's marketplace is updated{newer}",
            )
        return CheckResult(
            status=CheckStatus.INFORMATIONAL,
            detail=f"it runs from {self.plugin_root}, not from a marketplace, so nothing "
            f"updates it{newer}",
        )


# %% the command

plugin_updates_app = App(
    name="plugin-updates",
    help="Say whether the basstler plugin updates itself.",
)
"""
The command printing the update status as a ``check-setup.sh`` row's status and detail.
"""


@plugin_updates_app.default
def print_update_status(
    *, plugin_root: Path, latest_release: str = "", record: bool = False
) -> None:
    """
    Print whether the running plugin updates itself, as a status and a detail.

    :param plugin_root: The running plugin's directory.
    :param latest_release: basstler's latest release tag, empty when not read.
    :param record: Whether to keep the plugin's release and source as the
        :class:`SessionPluginRecord` of the user.
    """
    installation = PluginInstallation.from_session(
        plugin_root=plugin_root,
        project_root=Path(
            os.environ.get(ClaudeCodeVariable.PROJECT_DIRECTORY, Path.cwd())
        ),
    )
    running = ReleaseVersion.installed(distribution=Distribution.NOTES)
    if record:
        installation.record(running=running)
    status = installation.update_status(
        running=running, latest=ReleaseVersion.from_tag(tag=latest_release)
    )
    logger.info(status.fields)


if __name__ == "__main__":
    plugin_updates_app()
