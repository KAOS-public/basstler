"""
A scratch git repository whose one commit holds one file, for checks of a staged change.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

# %% the repository


@dataclass(frozen=True)
class CommittedFile:
    """
    A file copied into a new repository and committed there.
    """

    source: Path
    """
    The file whose content is committed.
    """

    name: str = "module.py"
    """
    The file's name in the repository.
    """

    def commit_into(self, directory: Path) -> Path:
        """
        :param directory: An empty directory, made a repository.
        :return: The committed file's path in it.
        """
        for arguments in (
            ["init", "--quiet"],
            ["config", "user.name", "Tester"],
            ["config", "user.email", "tester@example.com"],
        ):
            subprocess.run(["git", *arguments], cwd=directory, check=True)
        path = directory / self.name
        shutil.copy(self.source, path)
        subprocess.run(["git", "add", self.name], cwd=directory, check=True)
        subprocess.run(
            ["git", "commit", "--quiet", "-m", "Add"], cwd=directory, check=True
        )
        return path
