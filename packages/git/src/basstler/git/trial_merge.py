"""
Merging two commits to see where they conflict, without moving a branch or changing a
checkout's files.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from basstler.git.command_options import GitOption
from basstler.git.commands import (
    GitMergeTreeExitCode,
    GitOutputMarker,
    HasGitCommandRunner,
    TransientGitSetting,
)
from basstler.git.environment import GitVariable
from basstler.git.worktree import ScratchWorktree

# %% what a merge gives


@dataclass(frozen=True, kw_only=True)
class TrialMergeResult:
    """
    What merging one commit into another gives.
    """

    is_clean: bool
    """
    Whether git merged them without a conflict.
    """

    conflicting_paths: tuple[str, ...] = ()
    """
    Every path the merge conflicts in, sorted; empty too for a conflict in no one file,
    as between two renames of a directory.
    """


# %% the merge

VARIABLES_NAMING_A_CHECKOUT = frozenset(
    {
        GitVariable.DIRECTORY,
        GitVariable.COMMON_DIRECTORY,
        GitVariable.WORK_TREE,
        GitVariable.INDEX_FILE,
    }
)
"""
The variables that have git work on the checkout they name wherever it runs, which git
sets for a hook and for an alias.
"""


@dataclass(frozen=True, kw_only=True)
class TrialMerge(HasGitCommandRunner):
    """
    A merge of one commit into another whose outcome is only looked at.
    """

    base: str
    """
    The reference naming the commit merged into.
    """

    head: str
    """
    The reference naming the commit merged.
    """

    def result(self) -> TrialMergeResult:
        """
        :return: What merging them gives.
        :raises GitCommandFailed: If git cannot merge them for a reason other than a
            conflict.
        """
        merge = self.git.attempt(
            "merge-tree",
            GitOption.WRITE_TREE,
            GitOption.NAME_ONLY,
            GitOption.NO_MESSAGES,
            GitOption.NUL_TERMINATED,
            self.base,
            self.head,
        )
        if merge.exit_status == GitMergeTreeExitCode.USAGE:
            return self._result_in_a_worktree()
        # Git 2.43 exits as for a conflict where a commit is missing, without a tree.
        if merge.exit_status != GitMergeTreeExitCode.CONFLICT or not merge.output:
            merge.raise_if_failed()
        _, *paths = merge.output.split(GitOutputMarker.PATH_TERMINATOR)
        return TrialMergeResult(
            is_clean=merge.succeeded,
            conflicting_paths=tuple(sorted({path for path in paths if path})),
        )

    def _result_in_a_worktree(self) -> TrialMergeResult:
        """
        :meth:`result` for a git that merges only in a working tree, which is one of its
        own, removed afterwards.
        """
        base, head = (
            self.git.run("rev-parse", GitOption.VERIFY, f"{reference}^{{commit}}")
            for reference in (self.base, self.head)
        )
        repository = replace(
            self.git,
            working_directory=self.git.common_directory(),
            ignored_variables=VARIABLES_NAMING_A_CHECKOUT,
            settings=self._settings_of_a_worktree_merge(),
        )
        with ScratchWorktree.added_to(git=repository, commit=base) as worktree:
            merge = worktree.attempt(
                "merge",
                GitOption.RECURSIVE_STRATEGY,
                GitOption.NO_COMMIT,
                GitOption.NO_FAST_FORWARD,
                head,
            )
            if merge.exit_status != GitMergeTreeExitCode.CONFLICT:
                merge.raise_if_failed()
            return TrialMergeResult(
                is_clean=merge.succeeded,
                conflicting_paths=tuple(sorted(worktree.unmerged_paths())),
            )

    def _settings_of_a_worktree_merge(self) -> tuple[TransientGitSetting, ...]:
        """
        :return: The settings under which git runs no hook and no filter, records and
            reuses no resolution, and merges a commit nobody signed. A merge driver
            still runs, as it does where git needs no working tree.
        """
        listed = self.git.run(
            "config", GitOption.NUL_TERMINATED, GitOption.NAME_ONLY, GitOption.LIST
        )
        filters = {
            key.rpartition(".")[0]
            for key in listed.split(GitOutputMarker.PATH_TERMINATOR)
            if key.startswith("filter.")
        }
        return (
            TransientGitSetting(key="core.hooksPath", value="/dev/null"),
            TransientGitSetting(key="core.fsmonitor", value=""),
            TransientGitSetting(key="rerere.enabled", value="false"),
            TransientGitSetting(key="merge.verifySignatures", value="false"),
            *(
                TransientGitSetting(key=f"{name}.{command}", value="")
                for name in sorted(filters)
                for command in ("clean", "smudge", "process")
            ),
            *(
                TransientGitSetting(key=f"{name}.required", value="false")
                for name in sorted(filters)
            ),
        )
