"""
Tests for :mod:`basstler.setup.package_steps`: a session start comparing the plugin's
release with the package's.
"""

from __future__ import annotations

import importlib.metadata

import pytest

from basstler.github.basstler_project import BasstlerProject
from basstler.github.release_version import ReleaseVersion
from basstler.locations import BasstlerVariable
from basstler.package_map import Distribution
from basstler.personal_notes.contribution import NotesContribution
from basstler.playbook.playbook import Playbook
from basstler.playbook.session_start import SessionStart, SummaryRow
from basstler.setup import package_steps
from basstler.setup.environment import SetupBasstlerVariable
from basstler.setup.package_steps import ReleaseComparison

from basstler_testing.scratch_repository import ScratchRepository

PACKAGE_RELEASE = ReleaseVersion(major=1, minor=2, patch=0)
"""
The release of the installed package.
"""

OTHER_RELEASE = ReleaseVersion(major=1, minor=1, patch=0)
"""
A release before it.
"""

# %% the release row


@pytest.fixture
def plugin(
    scratch_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> ScratchRepository:
    """
    :return: The repository whose plugin the session runs, with
        :data:`PACKAGE_RELEASE` as the installed package.
    """
    scratch_repository.install_package()
    scratch_repository.plugin_root.mkdir()
    monkeypatch.setenv(
        BasstlerVariable.PLUGIN_ROOT, str(scratch_repository.plugin_root)
    )
    monkeypatch.delenv(SetupBasstlerVariable.REPOSITORY_URL, raising=False)
    monkeypatch.setattr(
        package_steps, "version", {Distribution.META_PACKAGE: str(PACKAGE_RELEASE)}.get
    )
    return scratch_repository


def release_row(plugin: ScratchRepository) -> str:
    """
    :param plugin: The repository whose plugin the session runs.
    :return: The line of its release row.
    """
    return ReleaseComparison().run(project_root=plugin.project_root).line


def test_a_plugin_and_a_package_of_one_release_are_named_together(
    plugin: ScratchRepository,
):
    """
    A released plugin is compared by the version its manifest names.
    """
    plugin.detach_plugin_from_checkout()
    plugin.release_plugin_as(version=str(PACKAGE_RELEASE))

    assert release_row(plugin) == f"plugin and package both at {PACKAGE_RELEASE.tag}"


def test_a_package_of_another_release_is_named_with_what_to_install(
    plugin: ScratchRepository,
):
    """
    An install that failed leaves another release's package in place, which the hooks
    may fail on.
    """
    plugin.detach_plugin_from_checkout()
    plugin.release_plugin_as(version=str(OTHER_RELEASE))

    assert release_row(plugin) == (
        f"the plugin is {OTHER_RELEASE.tag} but the package is {PACKAGE_RELEASE} - its "
        "hooks may pass what this package does not accept; start a new session, or "
        f"install 'basstler @ git+{BasstlerProject.repository.url}@{OTHER_RELEASE.tag}'"
    )


def test_what_to_install_names_the_configured_repository_without_its_credential(
    plugin: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    The row is printed into the session, where a credential must not stand.
    """
    plugin.detach_plugin_from_checkout()
    plugin.release_plugin_as(version=str(OTHER_RELEASE))
    monkeypatch.setenv(
        SetupBasstlerVariable.REPOSITORY_URL, "https://user:secret@example.com/fork"
    )

    assert release_row(plugin).endswith(
        f"install 'basstler @ git+https://***@example.com/fork@{OTHER_RELEASE.tag}'"
    )


def test_a_plugin_naming_no_release_pins_nothing(plugin: ScratchRepository):
    """
    A plugin copied from the source tree has a manifest without a version.
    """
    plugin.detach_plugin_from_checkout()

    assert release_row(plugin) == (
        f"the plugin names no release, so nothing pins package {PACKAGE_RELEASE} to it"
        " - reinstall the plugin from the marketplace"
    )


def test_a_plugin_in_a_checkout_runs_the_checkout_s_package(plugin: ScratchRepository):
    """
    Whatever the package's version is, both are the checkout's source.
    """
    assert release_row(plugin) == (
        f"plugin and package both run from the checkout {plugin.checkout_root.as_posix()}"
    )


def test_a_package_whose_version_cannot_be_read_is_not_compared(
    plugin: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    Nothing is said to match that was not read.
    """

    def refuse(distribution: Distribution) -> str:
        """
        :param distribution: The distribution asked for.
        """
        raise importlib.metadata.PackageNotFoundError(distribution)

    monkeypatch.setattr(package_steps, "version", refuse)

    rows = SessionStart(playbook=Playbook(components=(ReleaseComparison(),))).run(
        project_root=plugin.project_root, deadline_seconds=0
    )

    assert rows == (
        SummaryRow.from_failure(
            summary_label=ReleaseComparison.summary_label,
            error=importlib.metadata.PackageNotFoundError(Distribution.META_PACKAGE),
        ),
    )


# %% the default playbook


def test_the_step_is_in_the_default_playbook():
    """
    Every session start without a playbook of its own prints its row.
    """
    assert ReleaseComparison() in NotesContribution.playbook_components
