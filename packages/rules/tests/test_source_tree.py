"""
What may not sit directly in the source tree, checked here because this suite runs for
every change.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

from basstler.affected_tests import (
    PULL_REQUEST_UNREAD_FILE,
    SuiteRun,
    SuiteSelection,
)
from basstler.locations import PackageLocation
from basstler.package_map import Workspace

from basstler_testing.constants.paths import RepositoryLocation

# %% modules beside the packages


def test_no_module_sits_directly_in_the_source_tree():
    """
    The package's modules live under ``src/``, and nothing beside ``pyproject.toml`` is
    one: a module added there would never be imported.
    """
    stray_module_paths = sorted(
        str(path.relative_to(RepositoryLocation.ROOT.value))
        for path in PackageLocation.SOURCE_TREE.value.glob("*.py")
    )

    assert stray_module_paths == []


def test_a_module_added_to_the_source_tree_chooses_this_suite():
    """
    A pull request adding one runs
    :func:`test_no_module_sits_directly_in_the_source_tree`.
    """
    selection = SuiteSelection(
        run=SuiteRun(workspace=Workspace(root=PackageLocation.SOURCE_TREE.value)),
        changed_files=(PurePosixPath("added_module.py"),),
        unread_file=PULL_REQUEST_UNREAD_FILE,
    )

    assert [
        suite.tests
        for suite in selection.chosen_suites
        if Path(__file__).is_relative_to(suite.tests)
    ] == [Path(__file__).parent]
