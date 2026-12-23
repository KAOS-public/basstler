"""
Tests for :mod:`basstler.setup.package_steps`: a session start looking for what the
package requires, comparing the plugin's release with the package's, and removing the
environments of projects that are gone.
"""

from __future__ import annotations

import importlib.metadata
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from basstler.directory_tree import DirectoryTree
from basstler.github.basstler_project import BasstlerProject
from basstler.github.release_version import ReleaseVersion
from basstler.locations import BasstlerVariable, WorkspaceLocation
from basstler.package_map import Distribution
from basstler.personal_notes.contribution import NotesContribution
from basstler.playbook.playbook import Playbook
from basstler.playbook.session_start import SessionStart, StepReport, SummaryRow
from basstler.setup import package_steps
from basstler.setup.basstler_home import BasstlerHome
from basstler.setup.dependencies import (
    DependencyDeclaration,
    RequirementSource,
    UnreadableDependencyDeclarationError,
)
from basstler.setup.environment import SetupBasstlerVariable
from basstler.setup.package_environment import PackageEnvironment
from basstler.setup.package_steps import (
    AbandonedEnvironmentRemoval,
    InstalledDependencies,
    ReleaseComparison,
)
from basstler.text_file import TextFile

from basstler_testing.project_declaration import ProjectDeclaration
from basstler_testing.scratch_repository import ScratchRepository

PACKAGE_RELEASE = ReleaseVersion(major=1, minor=2, patch=0)
"""
The release of the installed package.
"""

OTHER_RELEASE = ReleaseVersion(major=1, minor=1, patch=0)
"""
A release before it.
"""

NONE_REMOVED = StepReport(line="none removed")
"""
The row of a session start that found nothing to remove.
"""

ENDED_PROCESS_IDENTIFIER = 2**22 + 1
"""
A process id above the highest one Linux gives, so no process has it.
"""

# %% the dependencies row


@pytest.fixture
def declaration(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """
    :return: Where the package's requirements are declared, a file not written yet.
    """
    path = tmp_path / WorkspaceLocation.METADATA
    monkeypatch.setattr(
        RequirementSource,
        "from_this_package",
        staticmethod(lambda: DependencyDeclaration(path=path)),
    )
    return path


def declare(declaration: Path, *dependencies: str) -> None:
    """
    :param declaration: Where the package's requirements are declared.
    :param dependencies: What the package requires.
    """
    TextFile(path=declaration).write(
        text=ProjectDeclaration(
            name=Distribution.META_PACKAGE, dependencies=dependencies
        ).to_toml()
    )


def test_an_environment_with_every_requirement_is_named(
    declaration: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    The environment is the one the hook names, whichever interpreter answers.
    """
    declare(declaration, "pytest>=1")
    monkeypatch.setenv(BasstlerVariable.ENVIRONMENT_DIRECTORY, str(tmp_path))

    assert InstalledDependencies().run(project_root=tmp_path) == StepReport(
        line=f"already installed in {tmp_path.as_posix()}"
    )


def test_the_environment_of_this_interpreter_is_named_where_none_is_given(
    declaration: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    As when the runner is started by hand.
    """
    declare(declaration)
    monkeypatch.delenv(BasstlerVariable.ENVIRONMENT_DIRECTORY, raising=False)

    assert InstalledDependencies().run(project_root=tmp_path) == StepReport(
        line=f"already installed in {Path(sys.prefix).as_posix()}"
    )


def test_a_missing_requirement_is_left_to_the_hook_to_install(
    declaration: Path, tmp_path: Path
):
    """
    A step cannot install into the environment it runs in, so it says nothing.
    """
    declare(declaration, "basstler-no-such-distribution>=1")

    assert InstalledDependencies().run(project_root=tmp_path) is None


def test_requirements_that_cannot_be_read_are_not_checked(
    declaration: Path, tmp_path: Path
):
    """
    Nothing is said to be installed that was not looked for.
    """
    rows = SessionStart(playbook=Playbook(components=(InstalledDependencies(),))).run(
        project_root=tmp_path, deadline_seconds=0
    )

    assert rows == (
        SummaryRow.from_failure(
            summary_label=InstalledDependencies.summary_label,
            error=UnreadableDependencyDeclarationError(declaration=declaration),
        ),
    )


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


# %% the environments row


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """
    :return: The directory of another project than the session's.
    """
    directory = tmp_path / "other-project"
    directory.mkdir()
    return directory


@pytest.fixture
def environment(
    project: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> PackageEnvironment:
    """
    :return: The package environment of :func:`project`, while the session runs its own.
    """
    monkeypatch.setenv(SetupBasstlerVariable.HOME, str(tmp_path / "home"))
    monkeypatch.delenv(BasstlerVariable.ENVIRONMENT_DIRECTORY, raising=False)
    home = BasstlerHome.from_current_user()
    environment = PackageEnvironment(
        home=home, directory=home.environments / "other-project-1"
    )
    environment.directory.mkdir(parents=True)
    TextFile(path=environment.project_record).write(text=f"{project.as_posix()}\n")
    return environment


def lock(environment: PackageEnvironment, process_identifier: int) -> None:
    """
    Hold an environment's install lock.

    :param environment: The environment.
    :param process_identifier: The process holding it.
    """
    environment.install_lock.directory.mkdir(parents=True)
    TextFile(path=environment.install_lock.holder_record).write(
        text=f"{process_identifier}\n"
    )


def environments_row(tmp_path: Path) -> StepReport:
    """
    :param tmp_path: Where the session runs.
    :return: The row of removing the abandoned environments.
    """
    return AbandonedEnvironmentRemoval().run(project_root=tmp_path)


def test_removes_every_environment_whose_project_is_gone(
    environment: PackageEnvironment, project: Path, tmp_path: Path
):
    """
    Each removed one is named, in the order of their names.
    """
    second = replace(
        environment, directory=environment.directory.with_name("other-project-2")
    )
    second.directory.mkdir()
    TextFile(path=second.project_record).write(text=f"{project.as_posix()}\n")
    project.rmdir()

    row = environments_row(tmp_path)

    assert row == StepReport(
        line=f"removed {environment.directory.as_posix()} "
        f"{second.directory.as_posix()} - their projects are gone"
    )
    assert list(environment.home.environments.iterdir()) == []


def test_keeps_the_environment_of_a_project_that_still_exists(
    environment: PackageEnvironment, tmp_path: Path
):
    """
    Keeps the environment of a project that still exists.
    """
    assert environments_row(tmp_path) == NONE_REMOVED
    assert environment.directory.is_dir()


@pytest.mark.parametrize("record", ["", "gone", "--path-format=absolute\n.git"])
def test_keeps_an_environment_whose_record_names_no_absolute_path(
    environment: PackageEnvironment, tmp_path: Path, record: str
):
    """
    A git older than 2.31 echoes the option asking it for an absolute path, so such a
    record says nothing about whether the project is gone.
    """
    TextFile(path=environment.project_record).write(text=f"{record}\n")

    assert environments_row(tmp_path) == NONE_REMOVED
    assert environment.directory.is_dir()


def test_keeps_an_environment_that_names_no_project(
    environment: PackageEnvironment, tmp_path: Path
):
    """
    One created before environments recorded their project may still be used.
    """
    environment.project_record.unlink()

    assert environments_row(tmp_path) == NONE_REMOVED
    assert environment.directory.is_dir()


def test_keeps_the_environment_a_live_install_holds(
    environment: PackageEnvironment,
    project: Path,
    tmp_path: Path,
    running_shell_process_id: int,
):
    """
    The process is the one bash knows, whose ids are its own on Windows.
    """
    lock(environment, running_shell_process_id)
    project.rmdir()

    assert environments_row(tmp_path) == NONE_REMOVED
    assert environment.directory.is_dir()


def test_removes_the_environment_an_ended_install_left_locked(
    environment: PackageEnvironment, project: Path, tmp_path: Path
):
    """
    The lock goes with the environment.
    """
    lock(environment, ENDED_PROCESS_IDENTIFIER)
    project.rmdir()

    environments_row(tmp_path)

    assert not environment.directory.exists()
    assert not environment.install_lock.directory.exists()


def test_never_removes_the_environment_the_session_runs(
    environment: PackageEnvironment,
    project: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    A session exported an environment whose project has since gone; it still runs it.
    """
    monkeypatch.setenv(
        BasstlerVariable.ENVIRONMENT_DIRECTORY, str(environment.directory)
    )
    project.rmdir()

    assert environments_row(tmp_path) == NONE_REMOVED
    assert environment.directory.is_dir()


def test_never_removes_the_environment_of_this_interpreter(
    environment: PackageEnvironment,
    project: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    Whatever the session names as its own, the one the step runs in is in use.
    """
    monkeypatch.setattr(sys, "prefix", str(environment.directory))
    monkeypatch.setenv(BasstlerVariable.ENVIRONMENT_DIRECTORY, str(tmp_path))
    project.rmdir()

    assert environments_row(tmp_path) == NONE_REMOVED
    assert environment.directory.is_dir()


def test_nothing_is_removed_where_there_are_no_environments(
    environment: PackageEnvironment, tmp_path: Path
):
    """
    As on a machine whose package comes from elsewhere.
    """
    DirectoryTree(root=environment.home.directory).remove()

    assert environments_row(tmp_path) == NONE_REMOVED


# %% the default playbook


def test_every_step_is_in_the_default_playbook():
    """
    Every session start without a playbook of its own prints their rows.
    """
    components = NotesContribution.playbook_components

    assert InstalledDependencies() in components
    assert ReleaseComparison() in components
    assert AbandonedEnvironmentRemoval() in components
