"""
State a repository keeps for its branches, one file for each.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from basstler.class_property import classproperty
from basstler.git.commands import GitCommandRunner
from basstler.plan.locations import PlanStateLocation


@dataclass(frozen=True, kw_only=True)
class BranchStateFiles(ABC):
    """
    The files a repository keeps one kind of state in, one per branch, shared by its
    worktrees.
    """

    git: GitCommandRunner
    """
    A checkout of the repository.
    """

    @classproperty
    @abstractmethod
    def directory_location(cls) -> PlanStateLocation:
        """
        The directory holding the files.
        """

    def path_for(self, *, branch: str) -> Path:
        """
        :return: The file keeping the state of *branch*.
        """
        directory = self.git.repository_state_path(location=self.directory_location)
        return directory / f"{branch}.json"
