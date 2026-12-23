"""
Keeps pytest from running the samples as tests of this repository.
"""

from __future__ import annotations

from pathlib import Path


def pytest_ignore_collect(collection_path: Path) -> bool:
    """
    :param collection_path: A file or directory among the samples.
    :return: That it is left out.
    """
    return True
