"""
Tests for ``scripts/review-triage.sh``: how it reads the pull request it is given and
prepares the clone basstler reads that pull request from.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, kw_only=True)
class InstalledTriage:
    """
    The script's home with basstler already installed at :data:`PINNED_COMMIT`, its
    interpreter replaced by one recording what it is asked to run.
    """

    home: Path
    """
    The directory the script keeps its environment and clones in.
    """
