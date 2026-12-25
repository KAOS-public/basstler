"""
Tests for :mod:`basstler.code_rules.source_project`: telling whether the project holding
a source file has basstler.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from basstler.code_rules.source_project import SourceProject
from basstler.locations import WorkspaceLocation

from basstler_testing.constants.paths import ProjectMetadataSnippets, ProjectToFix

# %% what the metadata tells


@pytest.mark.parametrize(
    ("metadata", "depends"),
    [
        *(
            (path, True)
            for path in sorted(ProjectMetadataSnippets.NAMING_BASSTLER.iterdir())
        ),
        *(
            (path, False)
            for path in sorted(ProjectMetadataSnippets.NOT_NAMING_BASSTLER.iterdir())
        ),
    ],
    ids=lambda value: value.stem if isinstance(value, Path) else None,
)
def test_only_a_project_certain_to_have_basstler_depends_on_it(
    metadata: Path, depends: bool, tmp_path: Path
):
    """
    Metadata that is incomplete or written wrongly tells nothing, and stops nothing.
    """
    shutil.copyfile(metadata, tmp_path / WorkspaceLocation.METADATA)

    assert SourceProject(directory=tmp_path).depends_on_basstler is depends


# %% the project holding a file


def test_a_file_belongs_to_the_innermost_project(tmp_path):
    """
    A project within another is asked for itself, not for the one around it.
    """
    inner = tmp_path / ProjectToFix.WITHOUT_BASSTLER.name
    shutil.copytree(ProjectToFix.REQUIRING_BASSTLER, tmp_path, dirs_exist_ok=True)
    shutil.copytree(ProjectToFix.WITHOUT_BASSTLER, inner)

    assert SourceProject.from_source_file(path=inner / "module.py") == SourceProject(
        directory=inner.resolve()
    )


def test_a_file_outside_every_project_has_none(tmp_path):
    """
    No directory above the file holds a ``pyproject.toml``.
    """
    assert SourceProject.from_source_file(path=tmp_path / "module.py") is None
