"""
Trying a change: applying it in a throwaway copy, running something there, and comparing
how it ends with and without the change.

.. note:: It knows nothing of what runs, which a :class:`Trial` decides.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from basstler.change_impact.exceptions import ChangeDoesNotMerge
from basstler.git.command_options import GitOption
from basstler.git.commands import HasGitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.worktree import ScratchWorktree

# %% what runs


class Trial(ABC):
    """
    Something that runs in a copy of the code and ends in named results.
    """

    @abstractmethod
    def results(self, copy: Path) -> Mapping[str, str]:
        """
        :param copy: The root of a copy of the code, which may be changed.
        :return: How each part of the run ended, by the part's name.
        """


# %% the comparison


@dataclass(frozen=True)
class ResultDifference:
    """
    One part of a run that ended differently with the change.
    """

    name: str
    """
    The part's name.
    """

    without_change: str | None
    """
    How it ended without the change, ``None`` when it did not run.
    """

    with_change: str | None
    """
    How it ended with the change, ``None`` when it did not run.
    """


@dataclass(frozen=True)
class ChangeTrial(HasGitCommandRunner):
    """
    A change of the repository, tried on a base it may not contain.
    """

    base: GitCommit
    """
    The commit the change is applied to.
    """

    head: GitCommit
    """
    The commit holding the change.
    """

    def changed_commit(self) -> GitCommit:
        """
        :return: The base with the change merged in, on no branch.
        :raises ChangeDoesNotMerge: If the two conflict.
        """
        if self.git.contains(self.base.object_hash, self.head.object_hash):
            return self.head
        merge = self.git.merge_commit(self.base, self.head, "Try a change on its base")
        if merge.conflicted_paths:
            raise ChangeDoesNotMerge(merge.conflicted_paths)
        return merge

    def results_at(self, commit: GitCommit, trial: Trial) -> Mapping[str, str]:
        """
        :return: How *trial* ends in a copy of *commit*, which is removed afterwards.
        """
        with ScratchWorktree.added_to(self.git) as copy:
            copy.run("checkout", GitOption.QUIET, GitOption.DETACH, commit.object_hash)
            return trial.results(copy.working_directory)

    @staticmethod
    def differences(
        without_change: Mapping[str, str], with_change: Mapping[str, str]
    ) -> tuple[ResultDifference, ...]:
        """
        :return: Each result of *with_change* that *without_change* does not hold, in
            name order.
        """
        return tuple(
            ResultDifference(name, without_change.get(name), with_change[name])
            for name in sorted(with_change)
            if without_change.get(name) != with_change[name]
        )
