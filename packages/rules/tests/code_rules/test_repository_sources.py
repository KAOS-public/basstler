"""
Tests that the sources the code rules are tested on are this repository's.
"""

from __future__ import annotations

from pathlib import Path

# %% the directories read


def test_every_source_directory_holds_python_files(
    source_directories: tuple[Path, ...], repository_sources: list[Path]
):
    """
    A directory that moved holds no file, and no file breaks no rule.
    """
    empty = [
        directory
        for directory in source_directories
        if not any(path.is_relative_to(directory) for path in repository_sources)
    ]
    assert empty == []
