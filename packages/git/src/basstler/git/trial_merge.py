"""
Merging two commits to see where they conflict, without moving a branch or changing a
checkout's files.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from basstler.git.base_and_head import BaseAndHead
from basstler.git_configuration import GitConfigurationKey
from basstler.git_option import GitOption
from basstler.git.commands import (
    GitMergeTreeExitCode,
    GitOutputMarker,
    HasGitCommandRunner,
    TransientGitSetting,
)
from basstler.git.revision import Revision
from basstler.git.worktree import ScratchWorktree
from basstler.git_subcommand import GitSubcommand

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


@dataclass(frozen=True, kw_only=True)
class TrialMerge(HasGitCommandRunner):
    """
    A merge of one commit into another whose outcome is only looked at.
    """

    revisions: BaseAndHead[Revision]
    """
    The commit merged into and the commit merged.
    """

    def result(self) -> TrialMergeResult:
        """
        :return: What merging them gives.
        :raises GitCommandFailed: If git cannot merge them for a reason other than a
            conflict.
        """
        merge = self.git.attempt(
            GitSubcommand.MERGE_TREE,
            GitOption.WRITE_TREE,
            GitOption.NAME_ONLY,
            GitOption.NO_MESSAGES,
            GitOption.NUL_TERMINATED,
            str(self.revisions.base),
            str(self.revisions.head),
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
        commits = self.revisions.apply_to_each(
            function=lambda revision: self.git.commit_at(revision=revision)
        )
        repository = replace(self.git, settings=self._settings_of_a_worktree_merge())
        with ScratchWorktree.added_to(
            git=repository, revision=commits.base
        ) as worktree:
            merge = worktree.attempt(
                GitSubcommand.MERGE,
                GitOption.RECURSIVE_STRATEGY,
                GitOption.NO_COMMIT,
                GitOption.NO_FAST_FORWARD,
                str(commits.head),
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
            GitSubcommand.CONFIGURATION,
            GitOption.NUL_TERMINATED,
            GitOption.NAME_ONLY,
            GitOption.LIST,
        )
        filters = {
            key.rpartition(".")[0]
            for key in listed.split(GitOutputMarker.PATH_TERMINATOR)
            if key.startswith("filter.")
        }
        return (
            TransientGitSetting(
                key=GitConfigurationKey.HOOKS_DIRECTORY, value="/dev/null"
            ),
            TransientGitSetting(key=GitConfigurationKey.FILE_SYSTEM_MONITOR, value=""),
            TransientGitSetting(
                key=GitConfigurationKey.RECORDED_RESOLUTIONS, value="false"
            ),
            TransientGitSetting(
                key=GitConfigurationKey.MERGE_VERIFIES_SIGNATURES, value="false"
            ),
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
