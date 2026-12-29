"""
Tests for changing the invoking checkout for a while: detaching it, and adding a scratch
worktree to it.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from basstler.directory_tree import DirectoryTree
from basstler.git.branch import Branch
from basstler.git.commands import GitCommandFailed, GitCommandRunner
from basstler.git.local_repository import LocalRepository
from basstler.git.revision import UnresolvedRevision
from basstler.git.worktree import (
    BranchInUse,
    DetachedCheckout,
    ScratchWorktree,
)
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.reference import ReferenceNamespace, SymbolicReference
from basstler.git_vocabulary.subcommand import GitSubcommand, WorktreeAction
from basstler.locations import WorkspaceLocation
from basstler.network_timeout import NETWORK_TIMEOUT
from basstler.text_file import TextFile

from basstler_testing.checkout_state import CheckoutState
from basstler_testing.started_by_git import GitStart, add_linked_worktree
from basstler_testing.fork_checkout import UPSTREAM_BASE, ForkCheckout
from basstler_testing.scratch_repository import ScratchRepository

# %% helpers


FIRST_FILE = "a-file"
"""
The file :meth:`ForkCheckout.create` commits first.
"""


class SwitchingBackFailed(RuntimeError):
    """
    Raised inside a detachment, standing for whatever failure a caller's work ends in.
    """


def move_branch_under_local_changes(checkout: ForkCheckout) -> None:
    """
    Move the checked-out branch to a commit changing :data:`FIRST_FILE`, and change that
    file in the working tree too, so switching back to the branch is refused.
    """
    moved = checkout.git.commit_files(
        parent=checkout.git.commit_at(
            revision=UnresolvedRevision(expression=UPSTREAM_BASE)
        ),
        files={FIRST_FILE: "the moved line"},
        message="move",
    )
    checkout.run_git(
        GitSubcommand.UPDATE_REFERENCE,
        f"{ReferenceNamespace.BRANCHES}/{UPSTREAM_BASE}",
        str(moved),
    )
    TextFile(path=checkout.project_root / FIRST_FILE).write(
        text="an uncommitted line\n"
    )


def fail_while_detached(checkout: ForkCheckout) -> None:
    """
    Fail inside a detachment whose switch back fails too.

    :raises SwitchingBackFailed: Always.
    """
    with DetachedCheckout.detaching(git=checkout.git):
        move_branch_under_local_changes(checkout)
        raise SwitchingBackFailed()


# %% detaching the checkout


def test_a_detachment_names_the_branch_of_the_checkout(fork_checkout: ForkCheckout):
    """
    A checkout on a branch is detached from that branch of its own repository.
    """
    detachment = DetachedCheckout.detaching(git=fork_checkout.git)
    assert detachment.branch == Branch(
        repository=LocalRepository(git=fork_checkout.git), name=UPSTREAM_BASE
    )


def test_a_detached_checkout_has_no_branch_to_return_to(fork_checkout: ForkCheckout):
    """
    A checkout already detached has no branch to put it back on.
    """
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.DETACH)
    assert DetachedCheckout.detaching(git=fork_checkout.git).branch is None


def test_a_detachment_puts_the_checkout_back_on_its_branch(fork_checkout: ForkCheckout):
    """
    The checkout is off its branch inside the detachment and on it again afterwards.
    """
    with DetachedCheckout.detaching(git=fork_checkout.git):
        inside = fork_checkout.git.checked_out_branch()
    assert (inside, fork_checkout.git.checked_out_branch()) == ("", UPSTREAM_BASE)


def test_switching_back_that_fails_is_raised(fork_checkout: ForkCheckout):
    """
    A checkout that cannot be put back on its branch is an error, not a checkout left
    detached without a word.
    """
    with pytest.raises(GitCommandFailed):
        with DetachedCheckout.detaching(git=fork_checkout.git):
            move_branch_under_local_changes(fork_checkout)


def test_switching_back_never_replaces_the_failure_on_its_way_out(
    fork_checkout: ForkCheckout,
):
    """
    While the work inside the detachment fails, a failing switch back leaves that
    failure to be raised.
    """
    with pytest.raises(SwitchingBackFailed):
        fail_while_detached(fork_checkout)


# %% the scratch worktree


def test_a_scratch_worktree_runs_git_outside_the_checkout(fork_checkout: ForkCheckout):
    """
    The worktree's runner works in a directory of its own, at the checkout's commit.
    """
    with ScratchWorktree.added_to(git=fork_checkout.git) as worktree:
        place = worktree.working_directory
        commit = worktree.commit_at(revision=UnresolvedRevision.head)
    assert (place != fork_checkout.project_root, commit) == (
        True,
        fork_checkout.git.commit_at(
            revision=UnresolvedRevision(expression=UPSTREAM_BASE)
        ),
    )


def test_a_scratch_worktree_is_removed_afterwards(fork_checkout: ForkCheckout):
    """
    Leaving the worktree removes its directory and its registration in the checkout.
    """
    with ScratchWorktree.added_to(git=fork_checkout.git) as worktree:
        place: Path = worktree.working_directory
    listed = fork_checkout.run_git(
        GitSubcommand.WORKTREE, WorktreeAction.LIST, GitOption.PORCELAIN
    )
    assert (place.exists(), str(place) in listed) == (False, False)


def test_a_scratch_worktree_keeps_the_network_timeout_of_its_checkout(
    fork_checkout: ForkCheckout,
):
    """
    A network command run in the worktree stops at the limit the checkout's runner has.
    """
    limited = GitCommandRunner.build_with_network_timeout(
        working_directory=fork_checkout.project_root
    )
    unlimited = GitCommandRunner(working_directory=fork_checkout.project_root)

    with ScratchWorktree.added_to(git=limited) as limited_worktree:
        limited_timeout = limited_worktree.silence_limit
    with ScratchWorktree.added_to(git=unlimited) as unlimited_worktree:
        unlimited_timeout = unlimited_worktree.silence_limit

    assert (limited_timeout, unlimited_timeout) == (NETWORK_TIMEOUT, None)


# %% a scratch worktree that is not added


@pytest.fixture
def temporary_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """
    :return: The empty directory every temporary directory of the test is made in.
    """
    directory = tmp_path / "temporary"
    directory.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", directory.as_posix())
    return directory


def test_a_scratch_worktree_git_refuses_leaves_no_directory_behind(
    fork_checkout: ForkCheckout, temporary_directory: Path
):
    """
    A checkout on a branch without a commit has nothing to check out in a worktree.
    """
    fork_checkout.run_git(
        GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.ORPHAN, "no-commit-yet"
    )

    with pytest.raises(GitCommandFailed):
        ScratchWorktree.added_to(git=fork_checkout.git)

    assert list(temporary_directory.iterdir()) == []


def test_a_scratch_worktree_whose_checkout_hook_fails_is_removed(
    scratch_repository: ScratchRepository, temporary_directory: Path
):
    """
    Git has added the worktree by the time the project's hook fails, so its registration
    is removed with its directory.
    """
    scratch_repository.write(relative_path=FIRST_FILE, content="the first line\n")
    scratch_repository.commit_everything(message="initial commit")
    listed_before = scratch_repository.run_git(
        GitSubcommand.WORKTREE, WorktreeAction.LIST, GitOption.PORCELAIN
    ).stdout
    scratch_repository.fail_after_every_checkout()

    with pytest.raises(GitCommandFailed):
        ScratchWorktree.added_to(git=scratch_repository.git)

    listed = scratch_repository.run_git(
        GitSubcommand.WORKTREE, WorktreeAction.LIST, GitOption.PORCELAIN
    ).stdout
    assert (list(temporary_directory.iterdir()), listed) == ([], listed_before)


# %% started by git itself


@pytest.mark.parametrize("start", GitStart)
@pytest.mark.parametrize("is_linked", [True, False])
def test_a_scratch_worktree_works_in_its_own_repository(
    fork_checkout: ForkCheckout, start: GitStart, is_linked: bool
):
    """
    A commit made in it is on no branch, whatever git's environment names.
    """
    checkout = fork_checkout.project_root
    if is_linked:
        checkout = add_linked_worktree(checkout=checkout, branch="linked")
    (checkout / "staged-file").touch()
    git = GitCommandRunner(working_directory=checkout)
    git.run(GitSubcommand.ADD, "staged-file")
    before = CheckoutState.read(checkout=checkout)

    with (
        start.start_this_process(checkout=checkout),
        ScratchWorktree.added_to(git=git) as worktree,
    ):
        (worktree.working_directory / "another-file").touch()
        worktree.run(GitSubcommand.ADD, "another-file")
        worktree.run(
            GitSubcommand.COMMIT,
            GitOption.QUIET,
            GitOption.MESSAGE,
            "a commit of its own",
        )
        parent = worktree.commit_at(
            revision=UnresolvedRevision(expression=f"{SymbolicReference.HEAD}~1")
        )

    assert parent == before.commit
    assert CheckoutState.read(checkout=checkout) == before


# %% a branch a worktree uses


def test_a_branch_in_use_names_how_to_free_it_from_a_directory_that_is_gone(
    fork_checkout: ForkCheckout,
):
    """
    Whether the directory comes back is the reader's to know.
    """
    worktree = add_linked_worktree(checkout=fork_checkout.project_root, branch="linked")
    DirectoryTree(root=worktree).remove()

    path = worktree.resolve().as_posix()
    assert BranchInUse(
        worktrees=fork_checkout.git.worktrees_using(branch="linked")
    ).explanation == (
        f"is checked out, rebased or bisected in '{path}'; only if '{path}' is gone for "
        f"good, free the branch with `git worktree remove --force --force {path}`"
    )


@pytest.mark.parametrize("keeps_its_git_file", [False, True])
def test_a_branch_in_use_names_no_command_where_the_directory_is_there(
    fork_checkout: ForkCheckout, keeps_its_git_file: bool
):
    """
    Git frees no branch from a directory that is still there, and its files are kept.
    """
    worktree = add_linked_worktree(checkout=fork_checkout.project_root, branch="linked")
    if not keeps_its_git_file:
        (worktree / WorkspaceLocation.GIT_DIRECTORY).unlink()

    assert BranchInUse(
        worktrees=fork_checkout.git.worktrees_using(branch="linked")
    ).explanation == (
        f"is checked out, rebased or bisected in '{worktree.resolve().as_posix()}'"
    )


@pytest.mark.parametrize("locked", [False, True])
def test_the_freeing_command_forgets_the_named_worktree_alone(
    fork_checkout: ForkCheckout, tmp_path: Path, locked: bool
):
    """
    Another one that is out of reach is as it was once it is back.
    """
    worktree = add_linked_worktree(checkout=fork_checkout.project_root, branch="linked")
    another = tmp_path / "another"
    fork_checkout.run_git(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        GitOption.DETACH,
        another.as_posix(),
    )
    (another / "staged-file").touch()
    GitCommandRunner(working_directory=another).run(GitSubcommand.ADD, "staged-file")
    before = CheckoutState.read(checkout=another)
    if locked:
        fork_checkout.run_git(
            GitSubcommand.WORKTREE, WorktreeAction.LOCK, worktree.as_posix()
        )
    DirectoryTree(root=worktree).remove()
    out_of_reach = another.rename(tmp_path / "out-of-reach")

    fork_checkout.run_git(*BranchInUse.freeing_command(worktree=worktree.resolve())[1:])

    assert fork_checkout.git.worktrees_using(branch="linked") == ()
    assert CheckoutState.read(checkout=out_of_reach.rename(another)) == before
