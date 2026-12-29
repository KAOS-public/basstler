"""
Fixtures the code rule checker tests share.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.locations import WorkspaceLocation

from basstler_testing.constants.paths import DatasetLocation, RepositoryLocation

# %% this repository's sources


@pytest.fixture(scope="session")
def source_directories() -> tuple[Path, ...]:
    """
    :return: The directories of every package and its tests, of the scripts and of what
        the tests share.
    """
    return (
        RepositoryLocation.ROOT / WorkspaceLocation.PACKAGES,
        RepositoryLocation.SCRIPTS.value,
        RepositoryLocation.ROOT / WorkspaceLocation.TEST_SUPPORT,
    )


@pytest.fixture(scope="session")
def repository_sources(source_directories: tuple[Path, ...]) -> list[Path]:
    """
    :return: Every Python file under :func:`source_directories`, leaving out the test
        data, whose snippets break rules on purpose.
    """
    return [
        path
        for directory in source_directories
        for path in directory.rglob("*.py")
        if not path.is_relative_to(DatasetLocation.DIRECTORY.value)
    ]
