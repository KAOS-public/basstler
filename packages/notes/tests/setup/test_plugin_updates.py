"""
Tests for telling whether the running basstler plugin updates itself.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from basstler.environment import UserDirectoryVariable
from basstler.github.basstler_project import BasstlerProject
from basstler.github.release_version import ReleaseVersion
from basstler.locations import (
    ClaudeCodeStateLocation,
    ClaudeCodeVariable,
    ProjectLocation,
    WorkspaceLocation,
)
from basstler.package_map import Distribution
from basstler.setup.basstler_home import BasstlerHome
from basstler.setup.environment import SetupBasstlerVariable
from basstler.setup.locations import BasstlerHomeFile
from basstler.setup.plugin_updates import (
    PluginInstallation,
    PluginSource,
    SessionPluginRecord,
)
from basstler.setup.report import CheckStatus
from basstler.text_file import TextFile

# %% an installation

MARKETPLACE = "basstler"
"""
The name the user installed the plugin's marketplace under.
"""


def write_json(path: Path, content: dict[str, Any]) -> None:
    """
    Write *content* to *path* as JSON, creating its directory.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    TextFile(path=path).write(text=json.dumps(content))


def marketplace_entry(auto_update: bool) -> dict[str, Any]:
    """
    :return: A marketplace entry as Claude Code writes it, updating itself or not.
    """
    return {
        "source": {"source": "github", "repo": "KAOS-public/basstler"},
        "autoUpdate": auto_update,
    }


@pytest.fixture
def state_directory(tmp_path: Path) -> Path:
    """
    :return: Claude Code's state directory, recording the marketplace without updates.
    """
    state = tmp_path / "claude"
    write_json(
        state / ClaudeCodeStateLocation.KNOWN_MARKETPLACES,
        {MARKETPLACE: marketplace_entry(False)},
    )
    return state


def installed_from_marketplace(
    state_directory: Path, tmp_path: Path
) -> PluginInstallation:
    """
    :return: The plugin as Claude Code installs it from :data:`MARKETPLACE`.
    """
    return PluginInstallation(
        plugin_root=state_directory
        / ClaudeCodeStateLocation.PLUGIN_CACHE
        / MARKETPLACE
        / "basstler"
        / "4.9.1",
        state_directory=state_directory,
        project_root=tmp_path / "project",
    )


# %% where it was installed from


def test_a_plugin_in_the_cache_was_installed_from_its_marketplace(
    state_directory: Path, tmp_path: Path
):
    """
    A plugin in the cache was installed from its marketplace.
    """
    assert installed_from_marketplace(state_directory, tmp_path).marketplace == (
        MARKETPLACE
    )


def test_a_plugin_synced_from_the_account_is_the_account_copy(
    state_directory: Path, tmp_path: Path
):
    """
    A plugin synced from the account is the account copy.
    """
    installation = PluginInstallation(
        plugin_root=state_directory
        / ClaudeCodeStateLocation.SYNCED_PLUGINS
        / "bucket"
        / "basstler",
        state_directory=state_directory,
        project_root=tmp_path,
    )

    assert (installation.marketplace, installation.is_account_copy) == (None, True)


# %% where its releases are published


def test_without_an_address_set_releases_are_read_from_the_project_s_repository(
    state_directory: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    With no other address set, the releases compared with are basstler's own.
    """
    monkeypatch.delenv(SetupBasstlerVariable.REPOSITORY_URL, raising=False)

    releases = installed_from_marketplace(
        state_directory, tmp_path
    ).published_releases()

    assert releases.remote == BasstlerProject.repository.clone_url


# %% whether it updates itself


@pytest.mark.parametrize(
    "settings_file",
    [
        ClaudeCodeStateLocation.KNOWN_MARKETPLACES,
        ClaudeCodeStateLocation.USER_SETTINGS,
        ProjectLocation.PROJECT_SETTINGS,
        ProjectLocation.LOCAL_PROJECT_SETTINGS,
    ],
)
def test_auto_update_turned_on_anywhere_means_it_updates_itself(
    state_directory: Path, tmp_path: Path, settings_file: Path
):
    """
    Claude Code's own record, the user's settings and the project's settings each turn
    updates on.
    """
    installation = installed_from_marketplace(state_directory, tmp_path)
    if settings_file == ClaudeCodeStateLocation.KNOWN_MARKETPLACES:
        write_json(
            state_directory / settings_file, {MARKETPLACE: marketplace_entry(True)}
        )
    elif settings_file == ClaudeCodeStateLocation.USER_SETTINGS:
        write_json(
            state_directory / settings_file,
            {"extraKnownMarketplaces": {MARKETPLACE: marketplace_entry(True)}},
        )
    else:
        write_json(
            installation.project_root / settings_file,
            {"extraKnownMarketplaces": {MARKETPLACE: marketplace_entry(True)}},
        )

    assert installation.updates_itself(marketplace=MARKETPLACE) is True


def test_without_auto_update_turned_on_it_does_not_update_itself(
    state_directory: Path, tmp_path: Path
):
    """
    Without auto update turned on it does not update itself.
    """
    assert (
        installed_from_marketplace(state_directory, tmp_path).updates_itself(
            marketplace=MARKETPLACE
        )
        is False
    )


# %% what the check says


def test_a_plugin_that_does_not_update_itself_needs_setup_naming_its_marketplace(
    state_directory: Path, tmp_path: Path
):
    """
    The row names the marketplace to turn updates on for in ``/plugin``.
    """
    status = installed_from_marketplace(state_directory, tmp_path).update_status(
        running=ReleaseVersion(major=4, minor=9, patch=1),
        latest=ReleaseVersion(major=4, minor=9, patch=1),
    )

    assert status.status == CheckStatus.NEEDS_SETUP
    assert f"choose '{MARKETPLACE}'" in status.detail


def test_a_plugin_that_updates_itself_is_set_up(state_directory: Path, tmp_path: Path):
    """
    A plugin that updates itself is set up.
    """
    write_json(
        state_directory / ClaudeCodeStateLocation.KNOWN_MARKETPLACES,
        {MARKETPLACE: marketplace_entry(True)},
    )

    status = installed_from_marketplace(state_directory, tmp_path).update_status(
        running=ReleaseVersion(major=4, minor=9, patch=1),
        latest=ReleaseVersion(major=4, minor=9, patch=1),
    )

    assert status.status == CheckStatus.OK


@pytest.mark.parametrize(
    ("latest", "says_newer"),
    [
        (ReleaseVersion(major=4, minor=10, patch=0), True),
        (ReleaseVersion(major=4, minor=9, patch=1), False),
        (None, False),
    ],
    ids=["newer", "current", "not read"],
)
def test_a_newer_release_is_said_only_when_one_is_out(
    state_directory: Path,
    tmp_path: Path,
    latest: ReleaseVersion | None,
    says_newer: bool,
):
    """
    A newer release is said only when one is out.
    """
    status = installed_from_marketplace(state_directory, tmp_path).update_status(
        running=ReleaseVersion(major=4, minor=9, patch=1), latest=latest
    )

    assert (f"basstler {latest} is out" in status.detail) is says_newer


def test_the_account_copy_is_context_not_a_setup_step(
    state_directory: Path, tmp_path: Path
):
    """
    ``/plugin``'s setting does not reach the copy synced from the account.
    """
    installation = PluginInstallation(
        plugin_root=state_directory
        / ClaudeCodeStateLocation.SYNCED_PLUGINS
        / "bucket"
        / "basstler",
        state_directory=state_directory,
        project_root=tmp_path,
    )

    status = installation.update_status(
        running=ReleaseVersion(major=4, minor=9, patch=1), latest=None
    )

    assert status.status == CheckStatus.INFORMATIONAL


def test_a_cloud_session_is_never_asked_to_turn_updates_on(
    state_directory: Path, tmp_path: Path
):
    """
    ``/plugin``'s setting does not reach a cloud session's plugin, even one in the
    marketplace cache with updates off.
    """
    local = installed_from_marketplace(state_directory, tmp_path)
    cloud = PluginInstallation(
        plugin_root=local.plugin_root,
        state_directory=local.state_directory,
        project_root=local.project_root,
        in_cloud_session=True,
    )

    assert cloud.update_status(
        running=ReleaseVersion(major=4, minor=9, patch=1), latest=None
    ).status == (CheckStatus.INFORMATIONAL)


# %% where the plugin comes from, as the local site is told


def test_each_installation_names_where_its_plugin_comes_from(
    state_directory: Path, tmp_path: Path
):
    """
    The cloud, a marketplace, the account copy, a checkout and any other directory are
    told apart, since each is updated its own way.
    """
    checkout = tmp_path / "checkout"
    (checkout / WorkspaceLocation.PACKAGES).mkdir(parents=True)
    (checkout / WorkspaceLocation.LOCK).touch()
    synced = state_directory / ClaudeCodeStateLocation.SYNCED_PLUGINS / "b" / "basstler"
    installations = {
        PluginSource.MARKETPLACE: installed_from_marketplace(state_directory, tmp_path),
        PluginSource.ACCOUNT_COPY: PluginInstallation(
            plugin_root=synced, state_directory=state_directory, project_root=tmp_path
        ),
        PluginSource.CLOUD: PluginInstallation(
            plugin_root=synced,
            state_directory=state_directory,
            project_root=tmp_path,
            in_cloud_session=True,
        ),
        PluginSource.CHECKOUT: PluginInstallation(
            plugin_root=checkout / "plugin",
            state_directory=state_directory,
            project_root=tmp_path,
        ),
        PluginSource.DIRECTORY: PluginInstallation(
            plugin_root=tmp_path / "elsewhere" / "plugin",
            state_directory=state_directory,
            project_root=tmp_path,
        ),
    }

    assert {
        source: installation.source for source, installation in installations.items()
    } == {source: source for source in installations}


def test_a_session_plugin_record_reads_back_as_it_was_written(tmp_path: Path):
    """
    The record a session writes is what the local site reads.
    """
    record = SessionPluginRecord(
        source=PluginSource.ACCOUNT_COPY,
        release=ReleaseVersion(major=6, minor=4, patch=2),
    )
    path = tmp_path / "home" / BasstlerHomeFile.SESSION_PLUGIN

    record.write(path=path)

    assert SessionPluginRecord.read(path=path) == record


def test_without_a_session_there_is_no_record(tmp_path: Path):
    """
    Before any session started, nothing is known of the plugin.
    """
    assert (
        SessionPluginRecord.read(path=tmp_path / BasstlerHomeFile.SESSION_PLUGIN)
        is None
    )


def test_the_record_is_kept_in_basstler_home(tmp_path: Path):
    """
    The record is kept where :data:`BASSTLER_HOME` points, as the session's environments
    are.
    """
    environment = {SetupBasstlerVariable.HOME: str(tmp_path)}

    assert SessionPluginRecord.path_for_current_user(environment=environment) == (
        tmp_path / BasstlerHomeFile.SESSION_PLUGIN
    )


def test_basstler_home_is_in_the_user_data_directory_where_no_variable_names_it(
    tmp_path: Path,
):
    """
    Unnamed, basstler's home is where its shell configuration puts it.
    """
    environment = {UserDirectoryVariable.DATA_HOME.variable: str(tmp_path)}

    assert BasstlerHome.from_current_user(environment=environment).directory == (
        tmp_path / BasstlerHomeFile.HOME_UNDER_DATA
    )


def test_recording_an_installation_keeps_the_plugin_for_the_site(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    The running plugin's release and source are recorded.
    """
    monkeypatch.delenv(ClaudeCodeVariable.REMOTE, raising=False)
    monkeypatch.setenv(SetupBasstlerVariable.HOME, str(tmp_path / "home"))
    plugin_root = tmp_path / "elsewhere" / "plugin"

    PluginInstallation.from_session(
        plugin_root=plugin_root, project_root=tmp_path
    ).record(running=ReleaseVersion.installed(distribution=Distribution.NOTES))

    assert SessionPluginRecord.read(
        path=SessionPluginRecord.path_for_current_user()
    ) == SessionPluginRecord(
        source=PluginSource.DIRECTORY,
        release=ReleaseVersion.installed(distribution=Distribution.NOTES),
    )
