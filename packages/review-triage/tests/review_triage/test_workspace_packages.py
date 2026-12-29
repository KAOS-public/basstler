"""
Tests for :mod:`basstler.review_triage.workspace_packages`: the plan splitting one
package into a directory per distribution, built from the base tree alone.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.code_modification.source_tree import SourceTree
from basstler.review_triage.workspace_packages import WorkspacePackagesPlan

from .samples import WorkspacePackagesSample

# %% the trees


@pytest.fixture(scope="module")
def single_package() -> SourceTree:
    """
    :return: The sample's single package, before the plan.
    """
    return SourceTree.from_directory(root=WorkspacePackagesSample.BASE_TREE.path)


@pytest.fixture(scope="module")
def split_package() -> SourceTree:
    """
    :return: The sample split into a directory per distribution, as the plan has to
        leave it.
    """
    return SourceTree.from_directory(root=WorkspacePackagesSample.HEAD_TREE.path)


@pytest.fixture(scope="module")
def replayed(single_package: SourceTree) -> SourceTree:
    """
    :return: The sample's base tree once the plan built from it is applied.
    """
    return (
        WorkspacePackagesPlan()
        .build(target=single_package)
        .apply(target=single_package)
        .result
    )


# %% where each file goes


@pytest.mark.parametrize(
    "path", sorted(WorkspacePackagesSample.HEAD_TREE.files()), ids=str
)
def test_each_file_of_the_split_tree_is_where_the_plan_puts_it(
    replayed: SourceTree, split_package: SourceTree, path: Path
):
    """
    Every module, template, test and helper lands where its distribution or the shared
    test support keeps it, its broken imports rewritten.
    """
    assert replayed.files.get(path) == split_package.files[path]


def test_the_plan_leaves_no_other_file(replayed: SourceTree, split_package: SourceTree):
    """
    Nothing stays at its old path, and the package's own initializer is gone.
    """
    assert sorted(replayed.files) == sorted(split_package.files)


def test_undoing_the_plan_restores_the_base_exactly(single_package: SourceTree):
    """
    The plan's inverse turns the split tree back into the single package.
    """
    applied = (
        WorkspacePackagesPlan()
        .build(target=single_package)
        .apply(target=single_package)
    )

    assert applied.inverse.apply(target=applied.result).result == single_package
