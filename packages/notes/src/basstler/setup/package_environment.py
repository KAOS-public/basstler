"""
The environments the package is installed into, one for each project, and the locks held
while installing into them.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from basstler.bash import Bash
from basstler.directory_tree import DirectoryTree
from basstler.locations import BasstlerVariable
from basstler.setup.basstler_home import BasstlerHome
from basstler.setup.exceptions import InstallLockError
from basstler.setup.locations import PackageEnvironmentFile, SetupScript

# %% the install lock


class InstallLockAnswer(StrEnum):
    """
    What :attr:`SetupScript.HOLD_INSTALL_LOCK` prints of the lock.
    """

    TAKEN = "taken"
    """
    The script holds it now.
    """

    HELD = "held"
    """
    Another process may still hold it.
    """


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

    @contextmanager
    def attempt(self) -> Iterator[bool]:
        """
        Take the lock, unless a process that may still run holds it, until the context
        ends.

        :return: The context, giving whether the lock was taken.
        :raises InstallLockError: If that could not be tried.
        """
        # Held by a bash of its own, as an install asks bash whether the holder still
        # runs: on Windows, bash's process ids are its own.
        with subprocess.Popen(
            Bash.locate(environment=os.environ).command(
                SetupScript.HOLD_INSTALL_LOCK.as_posix(),
                self.directory.as_posix(),
                self.holder_record.as_posix(),
            ),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding="utf-8",
        ) as holder:
            answer = holder.stdout.readline().strip()
            if answer not in tuple(InstallLockAnswer):
                raise InstallLockError(
                    directory=self.directory, reason=holder.stderr.read().strip()
                )
            yield answer == InstallLockAnswer.TAKEN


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
            record cannot be found, names no absolute path or names one that cannot be
            looked at, which tells nothing.
        """
        if not os.path.isfile(self.project_record):
            return False
        # Bash writes the path as the file system spells it, which need not be UTF-8.
        # os.fsdecode raises on Windows where it is not.
        record = self.project_record.read_bytes().decode(
            encoding=sys.getfilesystemencoding(), errors="surrogateescape"
        )
        project = Path(record.rstrip("\n"))
        if not project.is_absolute() or os.path.isdir(project):
            return False
        nearest = next(filter(os.path.isdir, project.parents), None)
        return nearest is not None and os.access(nearest, os.X_OK)

    def is_abandoned(self) -> bool:
        """
        :return: Whether nothing will use the environment again, unless an install that
            holds :attr:`install_lock` is about to.
        """
        return self.has_lost_its_project() and not self.is_the_session_s_own()

    def remove_if_abandoned(self) -> bool:
        """
        Remove the environment if it is still abandoned, keeping any install from
        beginning meanwhile, and the lock an ended install left on it.

        :return: Whether it was removed.
        """
        with self.install_lock.attempt() as is_taken:
            if not is_taken or not self.is_abandoned():
                return False
            if self.directory.is_symlink():
                self.directory.unlink()
            else:
                DirectoryTree(root=self.directory).remove()
            return True
