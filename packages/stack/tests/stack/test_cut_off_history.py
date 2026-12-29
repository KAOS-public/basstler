"""
Tests for telling which branches contain which in a shallow clone, whose missing history
may hold the branch asked about, against a real scratch fork.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pytest

from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.reference import ReferenceNamespace, SymbolicReference
from basstler.git_vocabulary.subcommand import (
    GitSubcommand,
    RemoteAction,
    RemoteSubcommand,
)
from basstler.maintenance.commands import PushCommand
from basstler.stack.checkout import CurrentCheckout, LandedBranches
from basstler.stack.commit_move import (
    CommitMoveAction,
    CommitMoveChecks,
    ProposedCommitMove,
)
from basstler.stack.exceptions import HistoryCutOff

from basstler_testing.constants.stack import RemoteName, StackBranch
from basstler_testing.fork_checkout import UPSTREAM_BASE, ForkCheckout
from basstler_testing.maintenance.fork import (
    FixtureFile,
    a_parent_and_child,
    a_stack,
    make_configuration,
    the_board,
)

from ..maintenance.recorded_fork import AlreadyResolvedPass

# %% a clone whose history is cut off


@pytest.fixture
def fork_with_a_stack(
    fork_checkout: ForkCheckout, monkeypatch: pytest.MonkeyPatch
) -> ForkCheckout:
    """
    The scratch fork with a parent and its child published, as the working directory the
    questions are asked in.

    :param fork_checkout: The scratch fork.
    :param monkeypatch: Moves the working directory into the fork.
    :return: The same fork.
    """
    a_parent_and_child(fork_checkout)
    monkeypatch.chdir(fork_checkout.project_root)
    return fork_checkout


def cut_off_history(
    checkout: ForkCheckout, *, remote: str, branch: str, depth: int = 1
) -> None:
    """
    Forget all but the last commits of a remote's branch, as a shallow clone never had
    the others.

    :param checkout: The checkout to forget them in.
    :param remote: The remote holding the branch.
    :param branch: The branch.
    :param depth: How many commits of it are kept.
    """
    checkout.run_git(
        RemoteSubcommand.FETCH, GitOption.QUIET, f"--depth={depth}", remote, branch
    )


def land_the_parent(checkout: ForkCheckout) -> None:
    """
    Publish the parent's commit and a later one as the upstream base.

    :param checkout: The scratch fork.
    """
    checkout.run_git(
        GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.DETACH, StackBranch.PARENT
    )
    checkout.commit(name=FixtureFile.ON_THE_BASE, content="a later commit\n")
    checkout.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        RemoteName.UPSTREAM,
        f"{SymbolicReference.HEAD}:{UPSTREAM_BASE}",
    )


def merge_the_child_beneath_the_parent(checkout: ForkCheckout) -> None:
    """
    Check the parent out with the child and a later commit merged into it, where a
    history cut off after two commits holds the parent's published tip but not the
    child's.

    :param checkout: The scratch fork.
    """
    checkout.run_git(
        GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.DETACH, StackBranch.CHILD
    )
    later = checkout.commit(name=FixtureFile.ON_THE_BASE, content="a later commit\n")
    checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, StackBranch.PARENT)
    checkout.run_git(
        GitSubcommand.MERGE,
        GitOption.QUIET,
        GitOption.NO_FAST_FORWARD,
        GitOption.NO_EDIT,
        str(later),
    )
    checkout.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        RemoteName.ORIGIN,
        f"{SymbolicReference.HEAD}:{ReferenceNamespace.BRANCHES}/{StackBranch.FEATURE}",
    )
    cut_off_history(
        checkout, remote=RemoteName.ORIGIN, branch=StackBranch.FEATURE, depth=2
    )


# %% history the remotes hold


def test_a_landed_branch_is_found_beyond_where_the_history_is_cut_off(
    fork_with_a_stack: ForkCheckout,
):
    """
    A landed branch is found beyond where the history is cut off.
    """
    land_the_parent(fork_with_a_stack)
    cut_off_history(fork_with_a_stack, remote=RemoteName.UPSTREAM, branch=UPSTREAM_BASE)
    configuration = make_configuration()

    CurrentCheckout.fetch(
        configuration=configuration, branches=[StackBranch.PARENT, StackBranch.CHILD]
    )

    landed = LandedBranches.from_checkout(configuration=configuration)
    assert [
        branch
        for branch in (StackBranch.PARENT, StackBranch.CHILD)
        if landed.contains(name=branch)
    ] == [StackBranch.PARENT]


def test_a_branch_is_found_in_another_beyond_where_the_history_is_cut_off(
    fork_with_a_stack: ForkCheckout,
):
    """
    A branch is found in another beyond where the history is cut off.
    """
    cut_off_history(
        fork_with_a_stack, remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
    )
    configuration = make_configuration()

    CurrentCheckout.fetch(
        configuration=configuration, branches=[StackBranch.PARENT, StackBranch.CHILD]
    )

    is_contained_by = CurrentCheckout.containment_predicate(configuration=configuration)
    assert is_contained_by(StackBranch.PARENT, StackBranch.CHILD)


# %% history the remotes do not hold


def test_refreshing_fails_when_the_fork_lacks_the_history_too(
    fork_with_a_stack: ForkCheckout, tmp_path: Path
):
    """
    Refreshing fails, naming the branch, when the fork lacks the history too.
    """
    shallow_fork = tmp_path / "shallow-fork.git"
    fork_with_a_stack.run_git(
        RemoteSubcommand.CLONE,
        GitOption.QUIET,
        GitOption.BARE,
        GitOption.LATEST_COMMIT_ONLY,
        f"--branch={StackBranch.CHILD}",
        fork_with_a_stack.fork_path.as_uri(),
        shallow_fork.as_posix(),
    )
    fork_with_a_stack.run_git(
        GitSubcommand.REMOTE,
        RemoteAction.SET_URL,
        RemoteName.ORIGIN,
        shallow_fork.as_uri(),
    )
    cut_off_history(
        fork_with_a_stack, remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
    )
    configuration = make_configuration()

    with pytest.raises(HistoryCutOff) as raised:
        CurrentCheckout.fetch(configuration=configuration, branches=[StackBranch.CHILD])

    assert raised.value.references == (
        str(configuration.reference_on_fork(name=StackBranch.CHILD)),
    )


# %% moving commits


def test_a_move_is_not_called_clear_when_the_child_may_be_beyond_the_cut(
    fork_with_a_stack: ForkCheckout,
):
    """
    A move is not called clear when the child may lie beyond where the history of the
    moved branch is cut off.
    """
    merge_the_child_beneath_the_parent(fork_with_a_stack)
    checks = CommitMoveChecks.from_checkout(
        stack=a_stack(fork_with_a_stack, the_board())
    )

    with pytest.raises(HistoryCutOff) as raised:
        checks.refusals(
            move=ProposedCommitMove(
                action=CommitMoveAction.PUSH,
                source=StackBranch.PARENT,
                destination=StackBranch.PARENT,
                destination_remote=RemoteName.ORIGIN,
            )
        )

    assert raised.value.references == (StackBranch.PARENT,)


def test_a_push_is_not_made_when_the_child_may_be_beyond_the_cut(
    fork_with_a_stack: ForkCheckout,
):
    """
    A push is not made when it may close the child's pull request as merged.
    """
    merge_the_child_beneath_the_parent(fork_with_a_stack)
    before = fork_with_a_stack.commit_on_the_fork(branch=StackBranch.PARENT)

    with pytest.raises(HistoryCutOff):
        PushCommand().run(
            maintenance=AlreadyResolvedPass.over(fork_with_a_stack, the_board()),
            arguments=argparse.Namespace(),
        )

    assert fork_with_a_stack.commit_on_the_fork(branch=StackBranch.PARENT) == before
