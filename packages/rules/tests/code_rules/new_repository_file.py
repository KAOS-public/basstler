"""
A scratch git repository holding one file, staged or committed, for checks of a staged
change.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from basstler.git.commands import GitCommandRunner
from basstler.git_vocabulary.configuration import GitConfigurationKey
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand

# %% the repository


@dataclass(frozen=True, kw_only=True)
class NewRepositoryFile:
    """
    A file copied into a new repository.
    """

    source: Path
    """
    The file whose content is copied.
    """

    name: str = "module.py"
    """
    The file's name in the repository.
    """

    def stage_into(self, *, directory: Path) -> Path:
        """
        :param directory: An empty directory, made a repository.
        :return: The staged file's path in it.
        """
        git = GitCommandRunner(working_directory=directory)
        git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
        path = directory / self.name
        shutil.copy(self.source, path)
        git.run(GitSubcommand.ADD, self.name)
        return path

    def commit_into(self, *, directory: Path) -> Path:
        """
        :param directory: An empty directory, made a repository.
        :return: The committed file's path in it.
        """
        path = self.stage_into(directory=directory)
        git = GitCommandRunner(working_directory=directory)
        git.run(GitSubcommand.CONFIGURATION, GitConfigurationKey.USER_NAME, "Tester")
        git.run(
            GitSubcommand.CONFIGURATION,
            GitConfigurationKey.USER_EMAIL,
            "tester@example.com",
        )
        git.run(GitSubcommand.COMMIT, GitOption.QUIET, GitOption.MESSAGE, "Add")
        return path
