"""
What the notes branch can receive while a save pushes to it, so that git refuses the
save's own push.
"""

from __future__ import annotations

import shlex
from enum import StrEnum

from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.scratch_repository import ScratchRepository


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

    def command_pushing_it(self, *, repository: ScratchRepository) -> str:
        """
        :param repository: The repository the save is made in.
        :return: The git command that pushes this commit, run in the save's worktree.
        """
        name = "save-meanwhile"
        remote = shlex.quote(repository.notes_remote_path.as_posix())
        repository.run_git(
            *("config", f"alias.{name}"),
            f"!git push --quiet --no-verify {remote} "
            f'"{self}:{ScratchBranch.PERSONAL_NOTES}"',
        )
        return name
