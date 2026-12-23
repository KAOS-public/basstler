"""
Tests for :mod:`basstler.playbook.playbook` and :mod:`basstler.playbook.contribution`.
"""

from __future__ import annotations

import shutil
from importlib.metadata import EntryPoint
from pathlib import Path

import pytest
from basstler_testing.constants.paths import PlaybookSnippet

from basstler.locations import WorkspaceLocation
from basstler.playbook import contribution
from basstler.playbook.contribution import (
    ContributionEntryPointGroup,
    PackageContribution,
)
from basstler.playbook.core_contribution import CoreContribution
from basstler.playbook.exceptions import ComponentNotInPlaybook, PlaybookNotDeclared
from basstler.playbook.playbook import DefaultPlaybook, Playbook, PlaybookFile

from .components import (
    EarlierContribution,
    LabelledComponent,
    LaterContribution,
    OtherKindComponent,
)

FIRST = LabelledComponent(label="first")
"""
A component every playbook below starts with.
"""

SECOND = OtherKindComponent(label="second")
"""
A component of another kind every playbook below starts with.
"""

# %% building a playbook


def test_with_components_adds_them_after_the_components_held():
    """
    Added components come last, after those already held.
    """
    added = LabelledComponent(label="added")

    assert Playbook(components=(FIRST, SECOND)).add_components(added) == Playbook(
        components=(FIRST, SECOND, added)
    )


def test_without_leaves_out_only_the_components_given():
    """
    Leaving one component out keeps every other one.
    """
    assert Playbook(components=(FIRST, SECOND)).without_components(FIRST) == Playbook(
        components=(SECOND,)
    )


def test_without_refuses_a_component_the_playbook_does_not_hold():
    """
    Leaving out a component the playbook lacks is a mistake, not a no-op.
    """
    with pytest.raises(ComponentNotInPlaybook):
        Playbook(components=(FIRST,)).without_components(SECOND)


def test_components_of_lists_only_that_kind_in_order():
    """
    Asking for one kind skips the other kinds and keeps the order.
    """
    later = LabelledComponent(label="later")

    assert Playbook(components=(FIRST, SECOND, later)).components_of(
        kind=LabelledComponent
    ) == (
        FIRST,
        later,
    )


# %% the default playbook


@pytest.fixture
def two_registered_contributions(monkeypatch):
    """
    Register :class:`LaterContribution` before :class:`EarlierContribution`, under entry
    point names sorting the other way.
    """
    registered = [
        EntryPoint(
            "b-later",
            f"{LaterContribution.__module__}:{LaterContribution.__name__}",
            ContributionEntryPointGroup.CONTRIBUTIONS,
        ),
        EntryPoint(
            "a-earlier",
            f"{EarlierContribution.__module__}:{EarlierContribution.__name__}",
            ContributionEntryPointGroup.CONTRIBUTIONS,
        ),
    ]
    monkeypatch.setattr(
        contribution,
        contribution.entry_points.__name__,
        lambda group: (
            registered if group == ContributionEntryPointGroup.CONTRIBUTIONS else []
        ),
    )


@pytest.mark.usefixtures("two_registered_contributions")
def test_installed_contributions_come_in_entry_point_name_order():
    """
    Contributions are ordered by entry point name, not registration order.
    """
    assert PackageContribution.installed_package_contributions() == (
        EarlierContribution,
        LaterContribution,
    )


@pytest.mark.usefixtures("two_registered_contributions")
def test_the_default_playbook_holds_every_installed_contribution_in_order():
    """
    The default playbook is every installed contribution's components, in order.
    """
    assert DefaultPlaybook().components == (
        *EarlierContribution.playbook_components,
        *LaterContribution.playbook_components,
    )


def test_the_installed_contributions_include_the_core_one():
    """
    Basstler-core registers its own contribution.
    """
    assert CoreContribution in PackageContribution.installed_package_contributions()


# %% a project's own playbook


@pytest.mark.usefixtures("two_registered_contributions")
def test_a_project_without_a_playbook_module_runs_the_default_playbook(tmp_path):
    """
    A project with no playbook module runs every installed contribution.
    """
    assert PlaybookFile(project_root=tmp_path).read() == DefaultPlaybook()


def test_a_project_runs_the_playbook_its_module_declares():
    """
    A project's playbook module decides the playbook.
    """
    assert PlaybookFile(project_root=PlaybookSnippet.DECLARED).read() == Playbook(
        components=CoreContribution.playbook_components
    )


def test_a_playbook_module_declaring_no_playbook_is_refused():
    """
    A playbook module that assigns no playbook is refused rather than ignored.
    """
    with pytest.raises(PlaybookNotDeclared):
        PlaybookFile(project_root=PlaybookSnippet.UNDECLARED).read()


# %% the playbook of the project a file belongs to


@pytest.fixture
def repository(tmp_path) -> Path:
    """
    :return: A repository in a directory that declares a playbook of its own, with a
        package in it.
    """
    declared = PlaybookFile(project_root=PlaybookSnippet.DECLARED)
    shutil.copy(declared.path, tmp_path)
    repository = tmp_path / "repository"
    (repository / WorkspaceLocation.GIT_DIRECTORY).mkdir(parents=True)
    (repository / "package").mkdir()
    return repository


def test_a_file_in_a_folder_belongs_to_the_project_above_it(repository):
    """
    The playbook at the repository's root is found from a file in any folder below it.
    """
    root_playbook = PlaybookFile(project_root=repository)
    shutil.copy(
        PlaybookFile(project_root=PlaybookSnippet.DECLARED).path, root_playbook.path
    )

    assert (
        PlaybookFile.from_project_file(path=repository / "package" / "module.py")
        == root_playbook
    )


def test_the_innermost_playbook_above_a_file_is_its_projects(repository):
    """
    A project within a repository chooses for itself.
    """
    package_playbook = PlaybookFile(project_root=repository / "package")
    for project_root in (repository, package_playbook.project_root):
        shutil.copy(
            PlaybookFile(project_root=PlaybookSnippet.DECLARED).path, project_root
        )

    assert (
        PlaybookFile.from_project_file(path=repository / "package" / "module.py")
        == package_playbook
    )


def test_a_playbook_outside_a_files_repository_is_not_its_projects(repository):
    """
    A repository without a playbook runs none it happens to be placed under.
    """
    found = PlaybookFile.from_project_file(path=repository / "package" / "module.py")

    assert found == PlaybookFile(project_root=repository)
    assert not found.is_present


def test_only_projects_of_the_current_directorys_repository_are_of_it(
    repository, monkeypatch
):
    """
    A repository around the current directory's, or within it, is another.
    """
    around, within = repository.parent, repository / "package" / "vendored"
    for other in (around, within):
        (other / WorkspaceLocation.GIT_DIRECTORY).mkdir(parents=True)
    monkeypatch.chdir(repository / "package")

    assert [
        project_root
        for project_root in (around, repository, repository / "package", within)
        if PlaybookFile(project_root=project_root).is_of_current_repository
    ] == [repository, repository / "package"]


def test_a_file_in_no_repository_is_the_current_directorys(tmp_path, monkeypatch):
    """
    Without a repository, the project is the one the command is run in.
    """
    monkeypatch.chdir(tmp_path)

    assert PlaybookFile.from_project_file(path=tmp_path / "package" / "module.py") == (
        PlaybookFile(project_root=tmp_path)
    )
