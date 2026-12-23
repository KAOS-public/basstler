"""
Puts the experiment's modules on the import path of its tests, and builds the small
project they rewrite.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, Path(__file__).parent.parent.as_posix())

from rewritten_project import RewrittenProject


@pytest.fixture
def project(tmp_path: Path) -> RewrittenProject:
    """
    A clone whose default branch made its dataclasses keyword-only after a branch left.
    """
    return RewrittenProject.in_directory(directory=tmp_path)
