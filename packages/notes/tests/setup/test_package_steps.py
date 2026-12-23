"""
Tests for :mod:`basstler.setup.package_steps`: a session start looking for what the
package requires, comparing the plugin's release with the package's, and removing the
environments of projects that are gone.
"""

from __future__ import annotations

import errno
import importlib.metadata
import os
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

UNPRINTABLE_SPACES = pytest.mark.parametrize(
    "unprintable_space", ["\N{NO-BREAK SPACE}", "\N{IDEOGRAPHIC SPACE}"]
)
"""
Spaces a directory's name may hold that Python does not count as printable.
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
            name=Distribution.NOTES, dependencies=dependencies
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


@UNPRINTABLE_SPACES
def test_a_complete_environment_whose_path_holds_an_unprintable_space_is_named(
    declaration: Path, monkeypatch: pytest.MonkeyPatch, unprintable_space: str
):
    """
    The space is shown as a plain one, which keeps the row.
    """
    declare(declaration)
    monkeypatch.setenv(
        BasstlerVariable.ENVIRONMENT_DIRECTORY, f"/a{unprintable_space}home/project-1"
    )

    assert InstalledDependencies().run(project_root=declaration.parent) == StepReport(
        line="already installed in /a home/project-1"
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


@UNPRINTABLE_SPACES
def test_a_checkout_whose_path_holds_an_unprintable_space_is_named(
    plugin: ScratchRepository, monkeypatch: pytest.MonkeyPatch, unprintable_space: str
):
    """
    The space is shown as a plain one, which keeps the row.
    """
    checkout = plugin.checkout_root.rename(
        plugin.checkout_root.with_name(f"a{unprintable_space}checkout")
    )
    monkeypatch.setenv(
        BasstlerVariable.PLUGIN_ROOT,
        str(checkout / plugin.plugin_root.relative_to(plugin.checkout_root)),
    )

    assert release_row(plugin) == (
        "plugin and package both run from the checkout "
        f"{checkout.with_name('a checkout').as_posix()}"
    )


@UNPRINTABLE_SPACES
def test_what_to_install_names_a_repository_whose_path_holds_an_unprintable_space(
    plugin: ScratchRepository, monkeypatch: pytest.MonkeyPatch, unprintable_space: str
):
    """
    A directory may be configured as the repository.
    """
    plugin.detach_plugin_from_checkout()
    plugin.release_plugin_as(version=str(OTHER_RELEASE))
    monkeypatch.setenv(
        SetupBasstlerVariable.REPOSITORY_URL, f"/a{unprintable_space}fork"
    )

    assert release_row(plugin).endswith(
        f"install 'basstler @ git+/a fork@{OTHER_RELEASE.tag}'"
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


@UNPRINTABLE_SPACES
def test_an_environment_whose_name_holds_an_unprintable_space_is_named(
    environment: PackageEnvironment,
    project: Path,
    tmp_path: Path,
    unprintable_space: str,
):
    """
    Its removal must not go unsaid; the space is shown as a plain one.
    """
    directory = environment.directory.rename(
        environment.directory.with_name(f"a{unprintable_space}project-1")
    )
    project.rmdir()

    row = environments_row(tmp_path)

    assert row == removed_row(directory.with_name("a project-1"))
    assert not directory.exists()


@UNPRINTABLE_SPACES
def test_an_environment_left_whose_name_holds_an_unprintable_space_is_named(
    tmp_path: Path, unprintable_space: str
):
    """
    The space is shown as a plain one here too.
    """
    refusal = PermissionError(errno.EACCES, os.strerror(errno.EACCES))

    row = AbandonedEnvironmentRemoval.row_of(
        removed=(), not_removed={tmp_path / f"a{unprintable_space}project-1": refusal}
    )

    assert row == StepReport(
        line=f"{NONE_REMOVED.line}; not removed: "
        f"{(tmp_path / 'a project-1').as_posix()} ({refusal})"
    )


def test_keeps_the_environment_of_a_project_that_still_exists(
    environment: PackageEnvironment, tmp_path: Path
):
    """
    Keeps the environment of a project that still exists.
    """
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


# %% environments in use again, or handled at the same time


def test_looking_for_abandoned_environments_removes_none(
    environment: PackageEnvironment, project: Path, tmp_path: Path
):
    """
    A session start may leave the look behind at its deadline, but never a removal.
    """
    project.rmdir()

    AbandonedEnvironmentRemoval().prepare(project_root=tmp_path)

    assert environment.directory.is_dir()


def test_keeps_an_environment_whose_install_began_after_the_look(
    environment: PackageEnvironment, project: Path, tmp_path: Path
):
    """
    The project came back, and a live process holds the lock by the time of the removal.
    """
    project.rmdir()
    removal = AbandonedEnvironmentRemoval().prepare(project_root=tmp_path)
    project.mkdir()

    with environment.install_lock.attempt() as is_taken:
        row = removal()
        lock_is_left = environment.install_lock.holder_record.is_file()

    assert is_taken
    assert row == NONE_REMOVED
    assert lock_is_left
    assert environment.directory.is_dir()


def test_keeps_an_environment_whose_project_came_back_after_the_look(
    environment: PackageEnvironment, project: Path, tmp_path: Path
):
    """
    Its install may be over already, so no lock tells of it.
    """
    project.rmdir()
    removal = AbandonedEnvironmentRemoval().prepare(project_root=tmp_path)
    project.mkdir()

    assert removal() == NONE_REMOVED
    assert environment.directory.is_dir()


def test_an_environment_another_session_start_removed_first_is_not_named(
    environment: PackageEnvironment, project: Path, tmp_path: Path
):
    """
    Two sessions that start at once find the same environments.
    """
    project.rmdir()
    first, second = (
        AbandonedEnvironmentRemoval().prepare(project_root=tmp_path) for _ in range(2)
    )
    first()

    assert second() == NONE_REMOVED


def test_an_environment_that_goes_while_it_is_looked_at_is_no_fault(
    environment: PackageEnvironment, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    Another session start may remove its record between two looks at it.
    """
    record = environment.project_record

    def disappear(looked_at: PackageEnvironment) -> bool:
        """
        :param looked_at: The environment looked at.
        """
        raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), str(record))

    monkeypatch.setattr(PackageEnvironment, "is_abandoned", disappear)

    assert environments_row(tmp_path) == NONE_REMOVED


# %% environments that cannot be handled


@pytest.fixture
def abandoned_beside(environment: PackageEnvironment, tmp_path: Path) -> Path:
    """
    :return: An abandoned environment listed after :func:`environment`, whose own
        project still exists.
    """
    directory = environment.directory.with_name("zebra-1")
    directory.mkdir()
    TextFile(path=replace(environment, directory=directory).project_record).write(
        text=f"{(tmp_path / 'gone').as_posix()}\n"
    )
    return directory


def removed_row(directory: Path) -> StepReport:
    """
    :param directory: The one environment removed.
    :return: The row naming it.
    """
    return StepReport(line=f"removed {directory.as_posix()} - their projects are gone")


def test_names_what_was_removed_and_what_could_not_be(
    environment: PackageEnvironment,
    abandoned_beside: Path,
    project: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    One that cannot be removed neither hides the others nor stops them.
    """
    project.rmdir()
    remove = DirectoryTree.remove
    refusal = PermissionError(errno.EACCES, os.strerror(errno.EACCES))

    def refuse_the_first(tree: DirectoryTree) -> None:
        """
        :param tree: The tree to remove.
        """
        if tree.root == environment.directory:
            raise refusal
        remove(tree)

    monkeypatch.setattr(DirectoryTree, "remove", refuse_the_first)

    assert environments_row(tmp_path) == StepReport(
        line=f"{removed_row(abandoned_beside).line}; not removed: "
        f"{environment.directory.as_posix()} ({refusal})"
    )


def test_an_environment_that_cannot_be_looked_at_is_named(
    environment: PackageEnvironment,
    abandoned_beside: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    Whether it is abandoned stays unknown, so it is kept.
    """
    is_abandoned = PackageEnvironment.is_abandoned
    refusal = PermissionError(errno.EACCES, os.strerror(errno.EACCES))

    def refuse_the_first(looked_at: PackageEnvironment) -> bool:
        """
        :param looked_at: The environment looked at.
        """
        if looked_at == environment:
            raise refusal
        return is_abandoned(looked_at)

    monkeypatch.setattr(PackageEnvironment, "is_abandoned", refuse_the_first)

    assert environments_row(tmp_path) == StepReport(
        line=f"{removed_row(abandoned_beside).line}; not removed: "
        f"{environment.directory.as_posix()} ({refusal})"
    )
    assert environment.directory.is_dir()


# %% the default playbook


def test_every_step_is_in_the_default_playbook():
    """
    Every session start without a playbook of its own prints their rows.
    """
    components = NotesContribution.playbook_components

    assert InstalledDependencies() in components
    assert ReleaseComparison() in components
    assert AbandonedEnvironmentRemoval() in components
