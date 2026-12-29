"""
What the notes branch can receive while a save pushes to it, so that git refuses the
save's own push.
"""

from __future__ import annotations

import shlex
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import pytest

from basstler.git_vocabulary.configuration import NamedConfigurationKey
from basstler.git_vocabulary.reference import SymbolicReference
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler_testing.constants.environment import MeanwhileHookVariable
from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.scratch_repository import GitHook, ScratchRepository


class SaveDuringPush(StrEnum):
    """
    A commit pushed to the notes branch from the worktree of a save, whose own commit is
    ``HEAD`` there.
    """

    ITS_OWN_COMMIT = SymbolicReference.HEAD.value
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
            *(GitSubcommand.CONFIGURATION, NamedConfigurationKey.ALIAS.key(name=name)),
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


@dataclass(frozen=True, kw_only=True)
class LostNotesRemote:
    """
    A notes remote that takes a save's push and is no repository any more afterwards.
    """

    remote: Path
    """
    The bare repository.
    """

    @classmethod
    def lose_during_the_next_push(
        cls, *, repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
    ) -> LostNotesRemote:
        """
        :param repository: The repository whose next save arrives, and is reported as
            refused.
        :param monkeypatch: What sets the variables the hook reads.
        :return: The remote it is lost on.
        """
        lost = cls(remote=repository.notes_remote_path)
        # Windows moves no directory a process works in, and git still serves the push.
        move = shlex.join(["mv", lost.head.as_posix(), lost.moved_head.as_posix()])
        run_during_the_next_push(
            repository,
            monkeypatch,
            command=SaveDuringPush.ITS_OWN_COMMIT.command_pushing_it(
                repository=repository, next_command=move
            ),
        )
        return lost

    @property
    def head(self) -> Path:
        """
        :return: The file without which git takes the directory for no repository.
        """
        return self.remote / SymbolicReference.HEAD

    @property
    def moved_head(self) -> Path:
        """
        :return: Where that file is while the remote is lost.
        """
        return self.remote / "HEAD.moved"

    def find_again(self) -> None:
        """
        Make the directory the repository it was.
        """
        self.moved_head.rename(self.head)
