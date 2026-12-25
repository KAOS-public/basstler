"""
What the notes branch can receive while a save pushes to it, so that git refuses the
save's own push.
"""

from __future__ import annotations

import shlex
from enum import StrEnum
from pathlib import Path

import pytest

from basstler_testing.constants.environment import MeanwhileHookVariable
from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.scratch_repository import GitHook, ScratchRepository


class SaveDuringPush(StrEnum):
    """
    A commit pushed to the notes branch from the worktree of a save, whose own commit is
    ``HEAD`` there.
    """

    ITS_OWN_COMMIT = "HEAD"
    """
    The save's commit arrives, though git reports the push as refused.
    """

    ITS_OWN_COMMIT_THEN_REPLACED = (
        "$(git commit-tree -p HEAD -m Meanwhile 'HEAD~1^{tree}')"
    )
    """
    The save's commit arrives, and another writer undoes its change on top of it.
    """

    THE_SAME_CONTENT = "$(git commit-tree -p HEAD~1 -m Meanwhile 'HEAD^{tree}')"
    """
    Another writer saves exactly what the save does.
    """

    def command_pushing_it(
        self, *, repository: ScratchRepository, next_command: str = "true"
    ) -> str:
        """
        :param repository: The repository the save is made in.
        :param next_command: A shell command run after the push.
        :return: The git command that does both, run in the save's worktree.
        """
        name = "save-meanwhile"
        remote = shlex.quote(repository.notes_remote_path.as_posix())
        repository.run_git(
            *("config", f"alias.{name}"),
            f"!git push --quiet --no-verify {remote} "
            f'"{self}:{ScratchBranch.PERSONAL_NOTES}" && {next_command}',
        )
        return name


def run_during_the_next_push(
    repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch, *, command: str
) -> None:
    """
    Have git run a command while this process pushes from a worktree of a repository.

    :param repository: The repository.
    :param monkeypatch: What sets the variables the hook reads.
    :param command: The git command, run once in the worktree pushed from.
    """
    repository.install_git_hook(
        hook=GitHook.PRE_PUSH, script=DatasetLocation.MEANWHILE_HOOK
    )
    monkeypatch.setenv(MeanwhileHookVariable.WORKTREE, Path().as_posix())
    monkeypatch.setenv(MeanwhileHookVariable.COMMAND, command)
