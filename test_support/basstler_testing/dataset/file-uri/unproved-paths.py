"""
Puts after ``file://`` an argument, a joined path and an attribute that nothing in the
file shows to be absolute.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path


def clone(remote: Path) -> None:
    """
    Clone the repository at *remote*.
    """
    subprocess.run(["git", "clone", f"file://{remote}", "clone"], check=True)


def url_of_page(root: Path, page: str) -> str:
    """
    :return: The location of a page.
    """
    return f"file://{root / page}"


@dataclass(frozen=True)
class Repository:
    """
    A repository on disk.
    """

    path: Path
    """
    The repository's directory.
    """

    @property
    def url(self) -> str:
        """
        The repository's location as a file URL.
        """
        return f"file://{self.path}"
