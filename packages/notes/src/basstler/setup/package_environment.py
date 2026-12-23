"""
The environments the package is installed into, one for each project, and the locks held
while installing into them.
"""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from basstler.bash import Bash
from basstler.directory_tree import DirectoryTree
from basstler.locations import BasstlerVariable
from basstler.setup.basstler_home import BasstlerHome
from basstler.setup.locations import PackageEnvironmentFile
from basstler.text_file import TextFile

# %% the install lock


@dataclass(frozen=True, kw_only=True)
class InstallLock:
    """
    A directory held while an environment is created or installed into.
    """

    directory: Path
    """
    The directory itself, which exists while the lock is taken.
    """

    @property
    def holder_record(self) -> Path:
        """
        The file naming the process that took the lock.
        """
        return self.directory / PackageEnvironmentFile.LOCK_HOLDER

    def is_held(self) -> bool:
        """
        :return: Whether the process that took the lock may still run.
        """
        if not self.holder_record.is_file():
            return False
        holder = TextFile(path=self.holder_record).read().strip()
        # Asked of bash, which wrote the id: on Windows its process ids are its own.
        asked = subprocess.run(
            Bash.locate(environment=os.environ).command(
                "-c", 'kill -0 "$1"', "bash", holder
            ),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return asked.returncode != 1


# %% the environment


@dataclass(frozen=True, kw_only=True)
class PackageEnvironment:
    """
    The virtual environment one project runs the package from.
    """

    home: BasstlerHome
    """
    The home directory the environment is kept in.
    """

    directory: Path
    """
    The environment itself.
    """

    @classmethod
    def all_in(cls, *, home: BasstlerHome) -> tuple[PackageEnvironment, ...]:
        """
        :param home: The home directory to list.
        :return: Every project's environment kept there, by name.
        """
        if not home.environments.is_dir():
            return ()
        return tuple(
            cls(home=home, directory=directory)
            for directory in sorted(home.environments.iterdir())
        )

    @property
    def project_record(self) -> Path:
        """
        The file naming the project the environment belongs to.
        """
        return self.directory / PackageEnvironmentFile.PROJECT_RECORD

    @property
    def install_lock(self) -> InstallLock:
        """
        The lock held while the environment is created or installed into.
        """
        return InstallLock(directory=self.home.install_locks / self.directory.name)

    def is_the_session_s_own(self) -> bool:
        """
        :return: Whether this session runs the package from the environment.
        """
        named = BasstlerVariable.ENVIRONMENT_DIRECTORY.read()
        in_use = {Path(sys.prefix).resolve(), Path(named or sys.prefix).resolve()}
        return self.directory.resolve() in in_use

    def has_lost_its_project(self) -> bool:
        """
        :return: Whether the project the environment records is gone; not so where the
            record is missing or names no absolute path, which tells nothing.
        """
        if not self.project_record.is_file():
            return False
        project = Path(TextFile(path=self.project_record).read().rstrip("\n"))
        return project.is_absolute() and not project.is_dir()

    def is_abandoned(self) -> bool:
        """
        :return: Whether nothing will use the environment again.
        """
        return (
            self.has_lost_its_project()
            and not self.is_the_session_s_own()
            and not self.install_lock.is_held()
        )

    def remove(self) -> None:
        """
        Remove the environment, and the lock an ended install left on it.
        """
        DirectoryTree(root=self.directory).remove()
        DirectoryTree(root=self.install_lock.directory).remove()
