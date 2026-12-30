"""
Hooks git runs in the repositories of a :class:`ForkCheckout`, which let a test act while
a command under test is at work.
"""

from __future__ import annotations

import shutil
from enum import StrEnum
from pathlib import Path

import pytest

from basstler_testing.constants.environment import MeanwhileHookVariable
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.fork_checkout import ForkCheckout

# %% the hooks, and where they live


class GitDirectory(StrEnum):
    """
    The directories of a bare repository a test writes into.
    """

    HOOKS = "hooks"
    """
    Where the repository's hooks live.
    """


class ServerHook(StrEnum):
    """
    The hooks a repository runs when it is pushed to, named as git looks them up.
    """

    PRE_RECEIVE = "pre-receive"
    """
    Runs before any reference is updated, refusing the whole push when it fails.
    """

    UPDATE = "update"
    """
    Runs after :attr:`PRE_RECEIVE` for each reference, refusing its update when it fails.
    """


class CheckoutHook(StrEnum):
    """
    The hooks a checkout runs, named as git looks them up.
    """

    PRE_REBASE = "pre-rebase"
    """
    Runs before the first commit is rebased.
    """

    POST_COMMIT = "post-commit"
    """
    Runs after each commit a rebase replays.
    """


# %% acting while git is at work


def work_in_another_worktree(
    monkeypatch: pytest.MonkeyPatch,
    fork_checkout: ForkCheckout,
    *,
    during: ServerHook | CheckoutHook,
    worktree: Path,
    command: str,
) -> None:
    """
    Have a git command run in another worktree while the restack is at work.

    :param monkeypatch: The test's patcher, which tells the hook what to run.
    :param fork_checkout: The checkout the restack runs from.
    :param during: The hook git runs at that moment.
    :param worktree: The worktree somebody works in.
    :param command: The git command they run, its words separated by spaces.
    """
    repository = (
        fork_checkout.fork_path
        if isinstance(during, ServerHook)
        else fork_checkout.project_root / ".git"
    )
    shutil.copy(
        DatasetLocation.MEANWHILE_HOOK, repository / GitDirectory.HOOKS / during
    )
    monkeypatch.setenv(MeanwhileHookVariable.WORKTREE, worktree.as_posix())
    monkeypatch.setenv(MeanwhileHookVariable.COMMAND, command)
