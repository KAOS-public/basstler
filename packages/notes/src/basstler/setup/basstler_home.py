"""
The directory where basstler keeps what it installs and records for the user.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from basstler.environment import UserDirectoryVariable
from basstler.setup.environment import SetupBasstlerVariable
from basstler.setup.locations import BasstlerHomeFile

# %% the home directory


@dataclass(frozen=True, kw_only=True)
class BasstlerHome:
    """
    Basstler's home directory, shared by every project and the local site's service.
    """

    directory: Path
    """
    The directory itself.
    """

    @classmethod
    def from_current_user(
        cls, *, environment: Mapping[str, str] = os.environ
    ) -> BasstlerHome:
        """
        :param environment: The environment that may name the directory.
        :return: The directory :attr:`SetupBasstlerVariable.HOME` names, else the one in
            the user's data directory, where the shell configuration puts it too.
        """
        named = environment.get(SetupBasstlerVariable.HOME)
        if named:
            return cls(directory=Path(named))
        return cls(
            directory=UserDirectoryVariable.DATA_HOME.directory(environment=environment)
            / BasstlerHomeFile.HOME_UNDER_DATA
        )

    @property
    def environments(self) -> Path:
        """
        The directory holding every project's package environment.
        """
        return self.directory / BasstlerHomeFile.ENVIRONMENTS

    @property
    def install_locks(self) -> Path:
        """
        The directory holding the environments' install locks.
        """
        return self.directory / BasstlerHomeFile.INSTALL_LOCKS
