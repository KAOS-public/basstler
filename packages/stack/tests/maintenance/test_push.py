"""
Tests for publishing a branch by hand: one command that checks the move and pushes only
when it is clear, against a real scratch fork.
"""

from __future__ import annotations

import argparse

import pytest

from basstler.exit_codes import StackExitCode
from basstler.git.commands import GitCommandFailed
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.reference import SymbolicReference
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.maintenance.commands import PushCommand

from basstler_testing.constants.stack import RemoteName, StackBranch
from basstler_testing.maintenance.fork import FixtureFile, a_parent_and_child, the_board
from basstler_testing.fork_checkout import ForkCheckout
from .recorded_fork import AlreadyResolvedPass

# %% a push the move checks clear


def test_the_checked_out_branch_is_published_to_the_same_branch_on_the_fork(
    fork_checkout: ForkCheckout,
):
    """
    The checked out branch is published to the same branch on the fork.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, StackBranch.CHILD)
    committed = fork_checkout.commit(name=FixtureFile.ON_THE_BASE, content="a fix\n")

    status = PushCommand().run(
        maintenance=AlreadyResolvedPass.over(fork_checkout, the_board()),
        arguments=argparse.Namespace(),
    )

    assert status is StackExitCode.SUCCESS
    assert fork_checkout.published_commit(
        remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
    ) == (committed)


def test_a_push_publishes_the_branch_where_a_tag_has_its_name(
    fork_checkout: ForkCheckout,
):
    """
    The branch is named in full, which no tag can be taken for.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.run_git(
        GitSubcommand.TAG, StackBranch.CHILD, f"{SymbolicReference.HEAD}~1"
    )
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, StackBranch.CHILD)
    committed = fork_checkout.commit(name=FixtureFile.ON_THE_BASE, content="a fix\n")

    status = PushCommand().run(
        maintenance=AlreadyResolvedPass.over(fork_checkout, the_board()),
        arguments=argparse.Namespace(),
    )

    assert status is StackExitCode.SUCCESS
    assert (
        fork_checkout.published_commit(
            remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
        )
        == committed
    )


# %% a push that must not be made


def test_a_push_that_would_close_a_child_as_merged_is_refused_and_not_made(
    fork_checkout: ForkCheckout,
):
    """
    The child's pull request targets the parent's branch on the fork.

    Pushing a parent that already contains every commit of its child - here by a merge made in the wrong
    direction - makes GitHub close the child's pull request as merged, though nothing of
    it was reviewed or landed, so the move check refuses the push.
    """
    a_parent_and_child(fork_checkout)
    before = fork_checkout.published_commit(
        remote=RemoteName.ORIGIN, branch=StackBranch.PARENT
    )
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, StackBranch.PARENT)
    fork_checkout.run_git(
        GitSubcommand.MERGE, GitOption.QUIET, GitOption.NO_EDIT, StackBranch.CHILD
    )

    status = PushCommand().run(
        maintenance=AlreadyResolvedPass.over(fork_checkout, the_board()),
        arguments=argparse.Namespace(),
    )

    assert status is StackExitCode.MOVE_REFUSED
    assert (
        fork_checkout.published_commit(
            remote=RemoteName.ORIGIN, branch=StackBranch.PARENT
        )
        == before
    )


def test_the_move_check_reads_the_branch_where_a_tag_has_its_name(
    fork_checkout: ForkCheckout,
):
    """
    The tag is where the branch was before it took its child in.
    """
    a_parent_and_child(fork_checkout)
    before = fork_checkout.published_commit(
        remote=RemoteName.ORIGIN, branch=StackBranch.PARENT
    )
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, StackBranch.PARENT)
    fork_checkout.run_git(GitSubcommand.TAG, StackBranch.PARENT)
    fork_checkout.run_git(
        GitSubcommand.MERGE, GitOption.QUIET, GitOption.NO_EDIT, StackBranch.CHILD
    )

    status = PushCommand().run(
        maintenance=AlreadyResolvedPass.over(fork_checkout, the_board()),
        arguments=argparse.Namespace(),
    )

    assert status is StackExitCode.MOVE_REFUSED
    assert (
        fork_checkout.published_commit(
            remote=RemoteName.ORIGIN, branch=StackBranch.PARENT
        )
        == before
    )


def test_a_push_the_fork_rejects_is_a_failed_git_command(fork_checkout: ForkCheckout):
    """
    A push the fork rejects because the branch diverged from its pushed head is reported
    as a failed git command, never forced.
    """
    a_parent_and_child(fork_checkout)
    published = fork_checkout.commit_on(
        branch=StackBranch.CHILD,
        name=FixtureFile.ON_THE_BASE,
        content="pushed elsewhere\n",
    )
    fork_checkout.run_git(
        GitSubcommand.RESET,
        GitOption.QUIET,
        GitOption.HARD,
        f"{SymbolicReference.HEAD}~1",
    )
    fork_checkout.commit(name=FixtureFile.ON_THE_BASE, content="a fix made here\n")

    with pytest.raises(GitCommandFailed):
        PushCommand().run(
            maintenance=AlreadyResolvedPass.over(fork_checkout, the_board()),
            arguments=argparse.Namespace(),
        )

    assert fork_checkout.published_commit(
        remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
    ) == (published)
