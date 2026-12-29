"""
Commands git starts itself, for the tests of what they leave of the user's checkout.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from enum import StrEnum
from pathlib import Path

import pytest

from basstler.bash import LocatedProgram
from basstler.environment import GitCheckoutVariable
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand, WorktreeAction

# %% what git gives the commands it starts


def read_from_git(*arguments: str, checkout: Path) -> str:
    """
    :param arguments: The git subcommand and its arguments.
    :param checkout: The checkout to read from, whatever this process's variables name.
    :return: Git's output, empty when it fails.
    """
    return subprocess.run(
        [LocatedProgram.GIT, *arguments],
        cwd=checkout,
        capture_output=True,
        encoding="utf-8",
        env={
            name: value
            for name, value in os.environ.items()
            if name not in GitCheckoutVariable
        },
    ).stdout.strip()


class GitStart(StrEnum):
    """
    The ways git starts a command of the user's.
    """

    ALIAS = "alias"
    """
    An alias that starts with an exclamation mark.
    """

    HOOK = "hook"
    """
    A hook of a commit.
    """

    def variables(self, *, checkout: Path) -> dict[str, str]:
        """
        :param checkout: The checkout git was run in.
        :return: What git sets for the command, which it starts at the checkout's root.
        """
        is_main_checkout = (checkout / ".git").is_dir()
        directory = (
            Path(".git")
            if is_main_checkout
            else Path(
                read_from_git(
                    GitSubcommand.REVISION_PARSE,
                    GitOption.ABSOLUTE_GIT_DIRECTORY,
                    checkout=checkout,
                )
            )
        )
        named = {} if is_main_checkout else {GitCheckoutVariable.DIRECTORY: directory}
        if self is GitStart.HOOK:
            named[GitCheckoutVariable.INDEX_FILE] = directory / "index"
        return {variable: path.as_posix() for variable, path in named.items()}

    @contextmanager
    def start_this_process(self, *, checkout: Path) -> Iterator[None]:
        """
        Let this process be one git started, until the context exits.

        :param checkout: The checkout git was run in.
        """
        with pytest.MonkeyPatch.context() as patch:
            for variable, value in self.variables(checkout=checkout).items():
                patch.setenv(variable, value)
            patch.chdir(checkout)
            yield


def add_linked_worktree(*, checkout: Path, branch: str) -> Path:
    """
    :param checkout: The checkout to add a worktree to.
    :param branch: The new branch it has checked out.
    :return: The worktree's root, beside the checkout.
    """
    worktree = checkout.with_name("linked-worktree")
    read_from_git(
        *(
            GitSubcommand.WORKTREE,
            WorktreeAction.ADD,
            GitOption.QUIET,
            GitOption.NEW_BRANCH,
            branch,
            worktree.as_posix(),
        ),
        checkout=checkout,
    )
    return worktree
