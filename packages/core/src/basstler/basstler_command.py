"""
The commands of a ``basstler`` command group: their names, and what each one runs.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import StrEnum

from basstler.class_property import classproperty
from basstler.exit_codes import ExitCode
from basstler.locations import PackageLocation

# %% names


class BasstlerCommand(StrEnum):
    """
    A command of one ``basstler`` command group, by the word that invokes it after the
    group's name.
    """

    @classproperty
    @abstractmethod
    def group(cls) -> str:
        """
        The word that invokes the command group after ``basstler``.
        """

    @property
    def invocation(self) -> str:
        """
        The command line running this command.
        """
        return f"{PackageLocation.DIRECTORY.name} {self.group} {self}"


# %% what a command runs


@dataclass(kw_only=True)
class ExecutableCommand(ABC):
    """
    A command with the arguments it is run with: each field is an option of the command
    line, and the docstrings are its help.
    """

    @classproperty
    @abstractmethod
    def command_name(cls) -> BasstlerCommand:
        """
        The name the command is invoked by.
        """

    @abstractmethod
    def run(self) -> ExitCode:
        """
        Do what the command is for.

        :return: The status the process ends with.
        """
