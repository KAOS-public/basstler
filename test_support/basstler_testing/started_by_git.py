"""
Commands git starts itself, for the tests of what they leave of the user's checkout.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import pytest

from basstler.bash import Bash
from basstler.environment import GitCheckoutVariable

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.scratch_repository import GitHook, ScratchRepository

# %% what git gives the commands it starts


def read_from_git(*arguments: str, checkout: Path) -> str:
    """
    :param arguments: The git subcommand and its arguments.
    :param checkout: The checkout to read from, whatever this process's variables name.
    :return: Git's output, empty when it fails.
    """
    return subprocess.run(
        ["git", *arguments],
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
                read_from_git("rev-parse", "--absolute-git-dir", checkout=checkout)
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


# %% what outlives a hook


@dataclass(frozen=True, kw_only=True)
class RecordedHookStart:
    """
    The start of a hook that ``dataset/environment-recording-hook.sh`` recorded.
    """

    repository: ScratchRepository
    """
    The project the hook ran in.
    """

    hook: GitHook
    """
    The hook that ran.
    """

    @classmethod
    def install_recorder(
        cls, *, repository: ScratchRepository, hook: GitHook
    ) -> RecordedHookStart:
        """
        :param repository: The project to give the recording hook.
        :param hook: The hook git runs it as.
        :return: The start it will record.
        """
        repository.install_git_hook(
            hook=hook, script=DatasetLocation.ENVIRONMENT_RECORDING_HOOK
        )
        return cls(repository=repository, hook=hook)

    @property
    def variables_file(self) -> Path:
        """
        :return: The commands setting the variables the hook had, missing until it ran.
        """
        hooks = self.repository.run_git("rev-parse", "--git-path", "hooks").stdout
        return self.repository.project_root / hooks.strip() / f"{self.hook}.environment"

    def run_afterwards(self, *command: str) -> subprocess.CompletedProcess[str]:
        """
        Run what the hook left running, once git has ended: with the hook's variables,
        but none that names a checkout, since the push's own is gone.

        :param command: The command, which works in the project.
        :return: The finished process.
        """
        forgotten = " ".join(GitCheckoutVariable)
        return subprocess.run(
            Bash.locate(environment=os.environ).command(
                *("-c", f'source "$1" && unset {forgotten} && shift && "$@"', "bash"),
                *(self.variables_file.as_posix(), *command),
            ),
            cwd=self.repository.project_root,
            capture_output=True,
            encoding="utf-8",
            env=self.repository.runner_environment(),
        )


# %% what a command leaves of a checkout


@dataclass(frozen=True, kw_only=True)
class CheckoutState:
    """
    What a command that works elsewhere leaves as it is in the user's checkout.
    """

    branch: str
    """
    The branch checked out, ``HEAD`` when there is none.
    """

    commit: str
    """
    The commit checked out.
    """

    index: str
    """
    Every file git has staged, with its content's hash.
    """

    changes: str
    """
    What differs from the commit.
    """

    configuration: str
    """
    The repository's own settings, its remotes among them.
    """

    @classmethod
    def read(cls, *, checkout: Path) -> CheckoutState:
        """
        :param checkout: The checkout's root.
        :return: Its state now.
        """
        return cls(
            branch=read_from_git(
                *("rev-parse", "--symbolic-full-name", "HEAD"), checkout=checkout
            ),
            commit=read_from_git("rev-parse", "HEAD", checkout=checkout),
            index=read_from_git("ls-files", "--stage", checkout=checkout),
            changes=read_from_git("status", "--porcelain", checkout=checkout),
            configuration=read_from_git(
                "config", "--local", "--list", checkout=checkout
            ),
        )


def add_linked_worktree(*, checkout: Path, branch: str) -> Path:
    """
    :param checkout: The checkout to add a worktree to.
    :param branch: The new branch it has checked out.
    :return: The worktree's root, beside the checkout.
    """
    worktree = checkout.with_name("linked-worktree")
    read_from_git(
        *("worktree", "add", "--quiet", "-b", branch, worktree.as_posix()),
        checkout=checkout,
    )
    return worktree
