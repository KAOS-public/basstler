"""
Test the setup checks of the plugin's and the package's releases.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from basstler.credential_redaction import CredentialRedaction
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteSubcommand
from basstler.github.release_version import ReleaseVersion
from basstler.locations import BasstlerVariable, ClaudeCodeVariable
from basstler.package_map import Distribution
from basstler.setup import release_checks
from basstler.setup.environment import SetupBasstlerVariable
from basstler.setup.plugin_updates import PluginInstallation
from basstler.setup.release_checks import BasstlerVersionCheck, PluginUpdatesCheck
from basstler.setup.report import CheckResult, CheckStatus
from basstler.setup.session_start_steps import PluginUpdatesReport
from basstler.shell_configuration import ShellConfigurationFunction
from basstler.text_file import TextFile

from basstler_testing.scratch_repository import ScratchRepository

from basstler_testing.inspected_clone import clone_of

# %% the releases


@pytest.fixture
def released_repository(
    notes_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> ScratchRepository:
    """
    :return: A repository whose installed plugin and package are release 1.0.0, the
        latest one the repository they come from has published.
    """
    monkeypatch.delenv(ClaudeCodeVariable.REMOTE, raising=False)
    monkeypatch.setenv(SetupBasstlerVariable.HOME, str(notes_repository.basstler_home))
    notes_repository.write_setup_prerequisites()
    monkeypatch.setenv(BasstlerVariable.PLUGIN_ROOT, str(notes_repository.plugin_root))
    monkeypatch.setenv(
        SetupBasstlerVariable.REPOSITORY_URL, str(notes_repository.project_root)
    )
    install(monkeypatch, version="1.0.0")
    notes_repository.release_plugin_as(version="1.0.0")
    notes_repository.run_git(GitSubcommand.TAG, "v1.0.0")
    return notes_repository


def install(monkeypatch: pytest.MonkeyPatch, *, version: str | None) -> None:
    """
    Make the interpreter's package another version.

    :param monkeypatch: What changes it.
    :param version: The version, ``None`` for no package.
    """
    found = [] if version is None else [SimpleNamespace(version=version)]
    monkeypatch.setattr(
        release_checks,
        "distributions",
        lambda name: iter(found if name == Distribution.META_PACKAGE else []),
    )


def test_a_plugin_and_a_package_of_one_release_pass(
    released_repository: ScratchRepository,
):
    """
    The row says that no newer one is out.
    """
    result = BasstlerVersionCheck().result(clone=clone_of(released_repository))

    assert result == CheckResult(
        status=CheckStatus.OK,
        detail="basstler 1.0.0, the plugin's own release, the latest release",
    )


def test_a_newer_release_is_named(released_repository: ScratchRepository):
    """
    As context: the plugin and the package still are one release.
    """
    released_repository.run_git(GitSubcommand.TAG, "v1.1.0")

    result = BasstlerVersionCheck().result(clone=clone_of(released_repository))

    assert result.status is CheckStatus.OK
    assert result.detail.endswith("; the latest release is v1.1.0")


def test_releases_that_cannot_be_read_are_said_not_to_be(
    released_repository: ScratchRepository,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    The plugin and the package are compared without them.
    """
    gone = str(tmp_path / "gone.git")
    monkeypatch.setenv(SetupBasstlerVariable.REPOSITORY_URL, gone)

    result = BasstlerVersionCheck().result(clone=clone_of(released_repository))

    assert result.status is CheckStatus.OK
    assert result.detail.endswith(f"; the latest release could not be read from {gone}")


def test_an_address_whose_releases_cannot_be_read_is_shown_redacted(
    released_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    The row is printed in every session.
    """
    address = "http://{user_info}@127.0.0.1:9/a-repository.git"
    monkeypatch.setenv(
        SetupBasstlerVariable.REPOSITORY_URL,
        address.format(user_info="a-user:an-invented-value"),
    )

    result = BasstlerVersionCheck().result(clone=clone_of(released_repository))

    shown = address.format(
        user_info=CredentialRedaction(known_credentials=()).replacement
    )
    assert result.detail.endswith(
        f"; the latest release could not be read from {shown}"
    )


def test_a_plugin_and_a_package_of_two_releases_are_told_how_to_be_one(
    released_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    The command is the shell configuration's own.
    """
    install(monkeypatch, version="0.9.0")
    monkeypatch.setattr(
        ShellConfigurationFunction,
        "run",
        lambda function, *, project_root: subprocess.CompletedProcess(
            args=(), returncode=0, stdout=f"{function} in {project_root}\n", stderr=""
        ),
    )

    result = BasstlerVersionCheck().result(clone=clone_of(released_repository))

    assert result == CheckResult(
        status=CheckStatus.MISMATCHED,
        detail=f"the plugin at {released_repository.plugin_root.as_posix()} is v1.0.0 "
        "but the package is basstler 0.9.0 - start a new session, or run: "
        f"{ShellConfigurationFunction.PRINT_BASSTLER_INSTALL_COMMAND} in "
        f"{released_repository.project_root}",
    )


def test_an_install_command_that_cannot_be_read_is_not_left_out(
    released_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    The row would otherwise tell the reader to run nothing.
    """
    install(monkeypatch, version="0.9.0")
    monkeypatch.setattr(
        ShellConfigurationFunction,
        "run",
        lambda function, *, project_root: subprocess.CompletedProcess(
            args=(), returncode=1, stdout="", stderr=""
        ),
    )

    with pytest.raises(subprocess.CalledProcessError):
        BasstlerVersionCheck().result(clone=clone_of(released_repository))


def test_a_plugin_naming_no_release_is_mismatched(
    released_repository: ScratchRepository,
):
    """
    Nothing pins the package to it.
    """
    TextFile(
        path=released_repository.plugin_root / ".claude-plugin" / "plugin.json"
    ).write(text="{}")

    result = BasstlerVersionCheck().result(clone=clone_of(released_repository))

    assert result.status is CheckStatus.MISMATCHED
    assert "names no release" in result.detail


def test_a_package_without_metadata_leaves_the_version_to_the_dependencies(
    released_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    Their row says what is not installed.
    """
    install(monkeypatch, version=None)

    result = BasstlerVersionCheck().result(clone=clone_of(released_repository))

    assert result.status is CheckStatus.INFORMATIONAL


def test_the_releases_are_listed_once_for_every_row_naming_the_latest(
    released_repository: ScratchRepository,
    git_calls: list[tuple[str, ...]],
):
    """
    The session start's own row included.
    """
    clone = clone_of(released_repository)

    PluginUpdatesReport().run(project_root=clone.project_root)
    BasstlerVersionCheck().result(clone=clone)
    PluginUpdatesCheck().result(clone=clone)

    assert [call[0] for call in git_calls].count(RemoteSubcommand.LIST_REMOTE) == 1


def test_the_plugin_updates_row_is_the_installation_s_own(
    released_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    With the newer release, and the release the session runs.
    """
    running, newer = (ReleaseVersion(major=1, minor=minor, patch=0) for minor in (0, 1))
    monkeypatch.setattr(ReleaseVersion, "installed", lambda distribution: running)
    released_repository.run_git(GitSubcommand.TAG, newer.tag)

    result = PluginUpdatesCheck().result(clone=clone_of(released_repository))

    assert result == PluginInstallation(
        plugin_root=released_repository.plugin_root,
        state_directory=released_repository.project_root / "no-state",
        project_root=released_repository.project_root,
    ).update_status(running=running, latest=newer)
    assert str(newer) in result.detail
