"""
Brings a branch up to date with the default branch, stepping across a rewrite of it by
repeating the rewrite on the branch instead of merging into its result.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePosixPath

from rewrites import KeywordOnlyRewrite

from basstler.git.commands import (
    GitCommandRunner,
    GitCommit,
    GitMergeTreeExitCode,
    MergeCommit,
)

# %% what an update came to


@dataclass(frozen=True, kw_only=True)
class CrossedRewrite:
    """
    A branch taken to the other side of a rewrite.
    """

    merge: MergeCommit
    """
    The merge with the rewrite, holding the conflicts it left, if any.
    """

    repeated_paths: tuple[PurePosixPath, ...]
    """
    The branch's files the rewrite was repeated on.
    """

    undecided: tuple[str, ...]
    """
    The places in the branch's own work the rewrite may apply to but was not repeated
    on, each as its file and what stands there.
    """


@dataclass(frozen=True, kw_only=True)
class BranchUpdate:
    """
    How far a branch came towards the default branch.
    """

    reached: str
    """
    The last commit without a conflict, the branch's head when nothing was merged.
    """

    crossed: CrossedRewrite | None
    """
    The rewrite stepped across, ``None`` when the branch needed none or stopped before.
    """

    stopped_at: str | None
    """
    The commit of the default branch that conflicts, ``None`` when there is none.
    """

    left_paths: frozenset[PurePosixPath]
    """
    The files left for a person at that commit.
    """


# %% the update


@dataclass(frozen=True, kw_only=True)
class OutdatedBranch:
    """
    A branch to merge the default branch into, in a clone whose branches stay as they
    are.
    """

    git: GitCommandRunner
    """
    The clone.
    """

    head: str
    """
    The branch's head.
    """

    default_branch: str
    """
    The commit of the default branch to come up to.
    """

    rewrite: KeywordOnlyRewrite | None
    """
    The rewrite to repeat, ``None`` to only merge.
    """

    def update(self) -> BranchUpdate:
        """
        :return: The branch merged with the default branch as far as that needs nobody.
        """
        if self.rewrite is None or not self.lacks_rewrite:
            return self.advance(start=self.head, target=self.default_branch)
        before = self.advance(start=self.head, target=self.rewrite_parent)
        if before.stopped_at:
            return before
        crossed = self.cross(head=before.reached)
        if crossed.merge.conflicted_paths:
            return BranchUpdate(
                reached=before.reached,
                crossed=crossed,
                stopped_at=self.rewrite.commit,
                left_paths=crossed.merge.conflicted_paths,
            )
        return self.advance(
            start=crossed.merge.object_hash,
            target=self.default_branch,
            crossed=crossed,
        )

    @cached_property
    def lacks_rewrite(self) -> bool:
        """
        Whether the default branch holds the rewrite and the branch does not.
        """
        return self.git.contains(
            candidate=self.rewrite.commit, descendant=self.default_branch
        ) and not self.git.contains(candidate=self.rewrite.commit, descendant=self.head)

    @cached_property
    def rewrite_parent(self) -> str:
        """
        The default branch just before the rewrite.
        """
        return self.git.parents_of(commit=self.rewrite.commit)[0]

    def advance(
        self, *, start: str, target: str, crossed: CrossedRewrite | None = None
    ) -> BranchUpdate:
        """
        Merge at once, or commit by commit when that conflicts.

        :param start: The commit to go on from.
        :param target: The commit of the default branch to merge.
        :param crossed: The rewrite stepped across before.
        :return: How far that came.
        """
        at_once = self.merge(head=start, target=target)
        if not at_once.conflicted_paths:
            return BranchUpdate(
                reached=at_once.object_hash,
                crossed=crossed,
                stopped_at=None,
                left_paths=frozenset(),
            )
        reached = start
        for commit in self.missing_commits(start=start, target=target):
            step = self.merge(head=reached, target=commit)
            if step.conflicted_paths:
                return BranchUpdate(
                    reached=reached,
                    crossed=crossed,
                    stopped_at=commit,
                    left_paths=step.conflicted_paths,
                )
            reached = step.object_hash
        return BranchUpdate(
            reached=reached, crossed=crossed, stopped_at=None, left_paths=frozenset()
        )

    def missing_commits(self, *, start: str, target: str) -> tuple[str, ...]:
        """
        :param start: A commit of the branch.
        :param target: A commit of the default branch.
        :return: The default branch's own commits up to the target the branch lacks, the
            oldest first.
        """
        listed = self.git.run(
            "rev-list", "--first-parent", "--reverse", target, f"^{start}"
        )
        return tuple(listed.split())

    def merge(self, *, head: str, target: str) -> MergeCommit:
        """
        :param head: The branch, as far as it came.
        :param target: The commit of the default branch to merge into it.
        :return: The merge, whether or not it conflicts.
        """
        return self.git.merge_commit(
            first=GitCommit(object_hash=head),
            second=GitCommit(object_hash=target),
            message=f"Merge {target[:9]} of the default branch",
        )

    def cross(self, *, head: str) -> CrossedRewrite:
        """
        Merge the rewrite with the rewrite repeated on both sides of the merge, so that
        only what the program does not repeat can conflict.

        :param head: The branch, or the branch merged with the default branch before the
            rewrite, which leaves the rewrite's own conflicts alone.
        :return: The branch after the rewrite.
        """
        shared = self.git.merge_base(first=head, second=self.rewrite_parent)
        changed = self.git.run("diff", "--name-only", "--no-renames", shared, head)
        paths = frozenset(changed.split("\n")) - {""}
        base = self.rewrite.apply(commit=shared, paths=paths)
        ours = self.rewrite.apply(commit=head, paths=paths)
        merge = self.git.attempt(
            "merge-tree",
            "--write-tree",
            "--name-only",
            "--no-messages",
            "--merge-base",
            self.repeated_commit(parent=shared, texts=base.texts),
            self.repeated_commit(parent=head, texts=ours.texts),
            self.rewrite.commit,
        )
        if merge.exit_status != GitMergeTreeExitCode.CONFLICT:
            merge.raise_if_failed()
        tree, *conflicted = merge.output.split("\n")
        first = GitCommit(object_hash=head)
        second = GitCommit(object_hash=self.rewrite.commit)
        return CrossedRewrite(
            merge=MergeCommit(
                object_hash=self.git.run(
                    "commit-tree",
                    tree,
                    "-p",
                    head,
                    "-p",
                    self.rewrite.commit,
                    "-m",
                    f"Repeat the rewrite {self.rewrite.commit[:9]} on this branch",
                ),
                first_parent=first,
                second_parent=second,
                conflicted_paths=frozenset(map(PurePosixPath, conflicted)),
            ),
            repeated_paths=tuple(PurePosixPath(path) for path in ours.texts),
            undecided=tuple(
                sorted((Counter(ours.places) - Counter(base.places)).elements())
            ),
        )

    def repeated_commit(self, *, parent: str, texts: dict[str, str]) -> str:
        """
        :param parent: A commit.
        :param texts: Files the rewrite was repeated on, by path.
        :return: The commit with these files in it.
        """
        return self.git.commit_files(
            parent=parent,
            files={path: text.removesuffix("\n") for path, text in texts.items()},
            message="The rewrite, repeated",
        )
