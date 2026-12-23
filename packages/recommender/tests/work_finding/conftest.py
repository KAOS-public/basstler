"""
The sample project the work finders search in these tests.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from basstler.git.commands import GitCommandRunner

from basstler_testing.constants.paths import DatasetLocation


@pytest.fixture
def clean_project(tmp_path: Path) -> Path:
    """
    :param tmp_path: pytest's per-test temporary directory.
    :return: The root of a git checkout of the sample project without a defect.
    """
    root = tmp_path / "project"
    shutil.copytree(DatasetLocation.PROJECT_WITHOUT_DEFECTS.value, root)
    git = GitCommandRunner(working_directory=root)
    git.run("init")
    git.run("add", "--all")
    return root
