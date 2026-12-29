"""
Changing the checkout a command was invoked in for a while, by detaching it or adding a
worktree to it, and saying which worktrees keep a branch where it is.
"""

from __future__ import annotations

import shlex
import tempfile
from abc import ABC, abstractmethod
from contextlib import ExitStack
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from basstler.bash import LocatedProgram
from basstler.directory_tree import DirectoryTree
from basstler.git.branch import Branch
from basstler.git.commands import GitCommandRunner, HasGitCommandRunner
from basstler.git.local_repository import LocalRepository
from basstler.git_vocabulary.option import GitOption
from basstler.git.revision import Revision, UnresolvedRevision
from basstler.git_vocabulary.subcommand import GitSubcommand, WorktreeAction

if TYPE_CHECKING:
    from types import TracebackType

# %% a change undone afterwards


@dataclass(frozen=True, kw_only=True)
class CheckoutChange(HasGitCommandRunner, ABC):
    """
    A change to the invoking checkout, :attr:`git`, undone when the context it is
    entered as exits.
    """

    @abstractmethod
    def undoing_command(self) -> tuple[str, ...]:
        """
        :return: The git command undoing the change, empty when nothing is to undo.
        """

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """
        Undo the change.

        While an exception is on its way out the undo is only attempted, so its failure
        never replaces that exception.

        :raises GitCommandFailed: If the undo fails while no exception is.
        """
        command = self.undoing_command()
        if not command:
            return
        if exception is not None:
            self.git.attempt(*command)
            return
        self.git.run(*command)


# %% the invoking checkout, detached


@dataclass(frozen=True, kw_only=True)
class DetachedCheckout(CheckoutChange):
    """
    The invoking checkout, detached at the same commit with the same files, so another
    worktree can check its branch out; it is put back on the branch afterwards.
    """

    branch: Branch[LocalRepository] | None
    """
    The branch it was on, ``None`` when it was already detached.
    """

    @classmethod
    def detaching(cls, *, git: GitCommandRunner) -> DetachedCheckout:
        """
        :param git: The checkout to detach.
        :return: The detachment, to be used as a context manager so it is undone.
        """
        name = git.checked_out_branch()
        if not name:
            return cls(git=git, branch=None)
        return cls(
            git=git, branch=Branch(repository=LocalRepository(git=git), name=name)
        )

    def __enter__(self) -> DetachedCheckout:
        """
        :return: This detachment, once the checkout is off its branch.
        """
        if self.branch is not None:
            self.git.run(GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.DETACH)
        return self

    def undoing_command(self) -> tuple[str, ...]:
        if self.branch is None:
            return ()
        return GitSubcommand.CHECKOUT, GitOption.QUIET, self.branch.name


# %% the worktree branches are switched in


@dataclass(frozen=True, kw_only=True)
class ScratchWorktree(CheckoutChange):
    """
    A worktree added to the invoking checkout outside the project, where branches are
    checked out without changing the checkout's files; the branches it moves are the
    repository's own.
    """

    worktree: GitCommandRunner
    """
    The runner switching branches in the worktree.
    """

    @classmethod
    def added_to(
        cls, *, git: GitCommandRunner, revision: Revision = UnresolvedRevision.head
    ) -> ScratchWorktree:
        """
        :param git: The checkout to add it to.
        :param revision: The commit to check out in it.
        :return: The worktree, detached at the commit, to be used as a context manager so
            it is removed again.
        :raises GitCommandFailed: If git cannot add it, which leaves nothing behind.
        """
        path = Path(tempfile.mkdtemp(prefix="basstler-worktree-"))
        added = cls(git=git, worktree=replace(git, working_directory=path))
        # Git has added the worktree already when a post-checkout hook of the project fails.
        with ExitStack() as removal_unless_added:
            removal_unless_added.callback(DirectoryTree(root=path).remove)
            removal_unless_added.push(added)
            git.run(
                GitSubcommand.WORKTREE,
                WorktreeAction.ADD,
                GitOption.QUIET,
                GitOption.DETACH,
                path.as_posix(),
                str(revision),
            )
            removal_unless_added.pop_all()
        return added

    def __enter__(self) -> GitCommandRunner:
        """
        :return: The runner to switch branches through.
        """
        return self.worktree

    def undoing_command(self) -> tuple[str, ...]:
        return (
            GitSubcommand.WORKTREE,
            WorktreeAction.REMOVE,
            GitOption.FORCE,
            str(self.worktree.working_directory),
        )


# %% a branch a worktree uses


@dataclass(frozen=True, kw_only=True)
class BranchInUse:
    """
    A branch that has to stay where it is because worktrees use it.
    """

    worktrees: tuple[Path, ...]
    """
    The directories of the worktrees, as :meth:`GitCommandRunner.worktrees_using` finds
    them.
    """

    @property
    def explanation(self) -> str:
        """
        :return: What the worktrees do with the branch, to be read after its name, and
            how to free it from those whose directory is gone.
        """
        places = self._quoted(worktrees=self.worktrees)
        used = f"is checked out, rebased or bisected in {places}"
        gone = tuple(worktree for worktree in self.worktrees if not worktree.exists())
        if not gone:
            return used
        commands = " and ".join(
            f"`{shlex.join(self.freeing_command(worktree=worktree))}`"
            for worktree in gone
        )
        return (
            f"{used}; only if {self._quoted(worktrees=gone)} is gone for good, "
            f"free the branch with {commands}"
        )

    @staticmethod
    def freeing_command(*, worktree: Path) -> tuple[str, ...]:
        """
        :param worktree: A worktree whose directory is gone.
        :return: The command that has git forget it, locked or not, and no other.
        """
        return (
            *(LocatedProgram.GIT, GitSubcommand.WORKTREE, WorktreeAction.REMOVE),
            *(GitOption.FORCE, GitOption.FORCE),
            worktree.as_posix(),
        )

    @staticmethod
    def _quoted(*, worktrees: tuple[Path, ...]) -> str:
        """
        :param worktrees: The directories to name.
        :return: Each of them in quotes.
        """
        return ", ".join(f"'{worktree.as_posix()}'" for worktree in worktrees)
