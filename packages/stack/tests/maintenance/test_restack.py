"""
Tests for fast-forwarding the fork's base and restacking its branches, the whole stack
or one subtree, against a real scratch fork.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from basstler.git.base_and_head import BaseAndHead
from basstler.directory_tree import DirectoryTree
from basstler.exit_codes import StackExitCode
from basstler.git_configuration import (
    GitConfigurationKey,
    NamedConfigurationKey,
)
from basstler.git_option import GitOption
from basstler.git.commands import (
    GitCommandFailed,
    GitCommandResult,
    GitCommandRunner,
    IntegrationStrategy,
    ProposedPush,
    PushLease,
)
from basstler.git.commit import GitCommit
from basstler.git.revision import Revision, UnresolvedRevision
from basstler.git_reference import (
    ReferenceNamespace,
    RevisionSuffix,
    SymbolicReference,
)
from basstler.git_subcommand import (
    GitSubcommand,
    RemoteAction,
    RemoteSubcommand,
    WorktreeAction,
)
from basstler.stack.commit_move import RefusalReason
from basstler.github.constants import MergeableState
from basstler.maintenance.commands import RestackCommand
from basstler.maintenance.fast_forward import (
    FastForwardOutcome,
    fast_forward,
)
from basstler.maintenance.posts import MaintenanceHandBackPost
from basstler.maintenance.restack_procedure import restack
from basstler.maintenance.restack_steps import (
    BranchOutcome,
    ConflictResponse,
    LeaveItToTheCaller,
    RestackOutcome,
    TellTheBranchOwner,
)
from basstler.stack.model import PullRequest

from basstler_testing.checkout_state import CheckoutState
from basstler_testing.started_by_git import GitStart, add_linked_worktree
from basstler_testing.constants.stack import RemoteName, StackBranch, StackLabel
from basstler_testing.github.pull_request_samples import (
    A_SESSION_LINK,
    PromotionSampleText,
    PullRequestHeadRepository,
    StackPullRequestNumber,
)
from basstler_testing.executable_stubs import NEEDS_SCRIPT_AS_EXECUTABLE
from basstler_testing.fork_checkout import UPSTREAM_BASE, ForkCheckout
from basstler_testing.git_hooks import ServerHook, work_in_another_worktree
from basstler_testing.maintenance.fork import (
    FixtureFile,
    a_board_entry,
    a_parent_and_child,
    a_stack,
    client_seeing_a_public_upstream,
    make_configuration,
    the_board,
)
from .recorded_fork import (
    AlreadyResolvedPass,
    RecordedLabelWrite,
    RecordingPullRequests,
)

# %% fast-forward


def test_the_fork_base_is_fast_forwarded_to_the_upstream(fork_checkout: ForkCheckout):
    """
    The fork base is fast forwarded to the upstream.
    """
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, UPSTREAM_BASE)
    advanced = fork_checkout.commit(name="another-file", content="upstream moved\n")
    fork_checkout.run_git(
        RemoteSubcommand.PUSH, GitOption.QUIET, RemoteName.UPSTREAM, UPSTREAM_BASE
    )
    fork_checkout.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        GitOption.FORCE,
        RemoteName.ORIGIN,
        f"{SymbolicReference.HEAD}~1:{UPSTREAM_BASE}",
    )
    fork_checkout.run_git(RemoteSubcommand.FETCH, GitOption.QUIET, RemoteName.ORIGIN)

    report = fast_forward(
        make_configuration(), fork_checkout.git, client_seeing_a_public_upstream()
    )

    assert report.outcome == FastForwardOutcome.PUSHED
    assert (
        fork_checkout.published_commit(remote=RemoteName.ORIGIN, branch=UPSTREAM_BASE)
        == advanced
    )


def test_the_fork_base_is_fast_forwarded_from_an_upstream_with_no_remote(
    fork_checkout: ForkCheckout,
):
    """
    A cloud session may not add the upstream as a remote, so a pass reaches it by URL.
    """
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, UPSTREAM_BASE)
    advanced = fork_checkout.commit(name="another-file", content="upstream moved\n")
    fork_checkout.run_git(
        RemoteSubcommand.PUSH, GitOption.QUIET, RemoteName.UPSTREAM, UPSTREAM_BASE
    )
    fork_checkout.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        GitOption.FORCE,
        RemoteName.ORIGIN,
        f"{SymbolicReference.HEAD}~1:{UPSTREAM_BASE}",
    )
    fork_checkout.run_git(RemoteSubcommand.FETCH, GitOption.QUIET, RemoteName.ORIGIN)
    fork_checkout.run_git(
        GitSubcommand.REMOTE, RemoteAction.REMOVE, RemoteName.UPSTREAM
    )
    configuration = replace(
        make_configuration(), upstream_location=fork_checkout.upstream_path.as_uri()
    )

    report = fast_forward(
        configuration, fork_checkout.git, client_seeing_a_public_upstream()
    )

    assert report.outcome == FastForwardOutcome.PUSHED
    assert (
        fork_checkout.published_commit(remote=RemoteName.ORIGIN, branch=UPSTREAM_BASE)
        == advanced
    )


def test_a_fork_base_already_level_with_the_upstream_is_left_alone(
    fork_checkout: ForkCheckout,
):
    """
    A fork base already level with the upstream is left alone.
    """
    report = fast_forward(
        make_configuration(), fork_checkout.git, client_seeing_a_public_upstream()
    )

    assert report.outcome == FastForwardOutcome.ALREADY_CURRENT


def test_a_non_fast_forward_is_refused_and_the_fork_base_is_untouched(
    fork_checkout: ForkCheckout,
):
    """
    The doctrine says stop rather than force; this makes it unable to force, and the
    assertion is on the destination ref rather than on the command having failed.
    """
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, UPSTREAM_BASE)
    fork_checkout.commit(name="a-fork-only-file", content="only on the fork\n")
    fork_checkout.run_git(
        RemoteSubcommand.PUSH, GitOption.QUIET, RemoteName.ORIGIN, UPSTREAM_BASE
    )
    fork_checkout.run_git(
        GitSubcommand.CHECKOUT,
        GitOption.QUIET,
        GitOption.MOVE_AND_CHECK_OUT,
        "a-divergent-line",
        f"{SymbolicReference.HEAD}~1",
    )
    fork_checkout.commit(name="an-upstream-only-file", content="only upstream\n")
    fork_checkout.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        GitOption.FORCE,
        RemoteName.UPSTREAM,
        f"{SymbolicReference.HEAD}:{UPSTREAM_BASE}",
    )
    fork_checkout.run_git(RemoteSubcommand.FETCH, GitOption.QUIET, RemoteName.ORIGIN)
    fork_checkout.run_git(RemoteSubcommand.FETCH, GitOption.QUIET, RemoteName.UPSTREAM)
    before = fork_checkout.published_commit(
        remote=RemoteName.ORIGIN, branch=UPSTREAM_BASE
    )

    report = fast_forward(
        make_configuration(), fork_checkout.git, client_seeing_a_public_upstream()
    )

    assert report.outcome == FastForwardOutcome.REFUSED_NOT_FAST_FORWARD
    assert (
        fork_checkout.published_commit(remote=RemoteName.ORIGIN, branch=UPSTREAM_BASE)
        == before
    )


def test_a_refused_push_of_the_fork_base_stops_the_pass(fork_checkout: ForkCheckout):
    """
    A refused push of the fork base stops the pass.
    """
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, UPSTREAM_BASE)
    fork_checkout.commit(name="another-file", content="upstream moved\n")
    fork_checkout.run_git(
        RemoteSubcommand.PUSH, GitOption.QUIET, RemoteName.UPSTREAM, UPSTREAM_BASE
    )
    fork_checkout.run_git(
        GitSubcommand.CONFIGURATION,
        NamedConfigurationKey.REMOTE_PUSH_URL.key(name=RemoteName.ORIGIN),
        str(fork_checkout.fork_path.parent / "nowhere.git"),
    )

    with pytest.raises(GitCommandFailed):
        fast_forward(
            make_configuration(), fork_checkout.git, client_seeing_a_public_upstream()
        )


# %% restack


def an_unrelated_history_on(fork_checkout: ForkCheckout, branch: str) -> None:
    """
    Republish a branch on a root commit of its own, sharing no history with the stack.

    A merge refuses this outright, so it is a way to stop an integration before it
    begins that depends on nothing but what the fork carries.

    :param fork_checkout: The checkout to republish the branch from.
    :param branch: The branch to republish.
    """
    fork_checkout.run_git(
        GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.ORPHAN, "an-unrelated-root"
    )
    fork_checkout.run_git(
        GitSubcommand.REMOVE, GitOption.QUIET, GitOption.RECURSIVE, GitOption.FORCE, "."
    )
    fork_checkout.commit(name="an-unrelated-file", content="a history of its own\n")
    fork_checkout.run_git(
        GitSubcommand.BRANCH, GitOption.FORCE, branch, SymbolicReference.HEAD
    )
    fork_checkout.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        GitOption.FORCE,
        RemoteName.ORIGIN,
        f"{branch}:{branch}",
    )
    fork_checkout.run_git(RemoteSubcommand.FETCH, GitOption.QUIET, RemoteName.ORIGIN)


def test_a_branch_whose_parent_has_not_moved_is_reported_up_to_date(
    fork_checkout: ForkCheckout,
):
    """
    A branch whose parent has not moved is reported up to date.
    """
    a_parent_and_child(fork_checkout)

    outcomes = restack(
        a_stack(fork_checkout, the_board()), fork_checkout.git, RecordingPullRequests()
    )

    assert [outcome.outcome for outcome in outcomes] == [
        RestackOutcome.UP_TO_DATE,
        RestackOutcome.UP_TO_DATE,
    ]


def test_a_branch_whose_parent_moved_is_integrated_and_pushed(
    fork_checkout: ForkCheckout,
):
    """
    A branch whose parent moved is integrated and pushed.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name=fork_checkout.own_file(branch=StackBranch.PARENT),
        content="the parent moved\n",
    )
    before = fork_checkout.published_commit(
        remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
    )

    outcomes = restack(
        a_stack(fork_checkout, the_board()), fork_checkout.git, RecordingPullRequests()
    )

    child = next(outcome for outcome in outcomes if outcome.branch == StackBranch.CHILD)
    assert child.outcome == RestackOutcome.PUSHED
    after = fork_checkout.published_commit(
        remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
    )
    assert after != before
    assert child.pushed_commit == after


def test_a_branch_is_integrated_where_git_merges_only_by_fast_forward(
    fork_checkout: ForkCheckout,
):
    """
    A person's setting for their own merges does not stop a restack.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name=fork_checkout.own_file(branch=StackBranch.PARENT),
        content="the parent moved\n",
    )
    fork_checkout.git.run(
        GitSubcommand.CONFIGURATION, GitConfigurationKey.MERGE_FAST_FORWARD, "only"
    )

    outcomes = restack(
        a_stack(fork_checkout, the_board()), fork_checkout.git, RecordingPullRequests()
    )

    child = next(outcome for outcome in outcomes if outcome.branch == StackBranch.CHILD)
    assert child.outcome is RestackOutcome.PUSHED
    assert child.pushed_commit == fork_checkout.published_commit(
        remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
    )


def test_a_conflicting_integration_pushes_nothing_and_names_the_files(
    fork_checkout: ForkCheckout,
):
    """
    A conflicting integration pushes nothing and names the files.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name=FixtureFile.CONTESTED,
        content="the parent's version\n",
    )
    fork_checkout.commit_on(
        branch=StackBranch.CHILD,
        name=FixtureFile.CONTESTED,
        content="the child's version\n",
    )
    before = fork_checkout.published_commit(
        remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
    )

    outcomes = restack(
        a_stack(fork_checkout, the_board()), fork_checkout.git, RecordingPullRequests()
    )

    child = next(outcome for outcome in outcomes if outcome.branch == StackBranch.CHILD)
    assert child.outcome == RestackOutcome.CONFLICT
    assert child.conflicting_paths == (FixtureFile.CONTESTED,)
    assert (
        fork_checkout.published_commit(
            remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
        )
        == before
    )


def a_local_commit_never_published(
    fork_checkout: ForkCheckout, branch: str
) -> GitCommit:
    """
    Commit on a branch without publishing it, as a resolved conflict is before its push.

    :param fork_checkout: The checkout to commit in.
    :param branch: The branch to commit on.
    :return: The commit, which only this checkout has.
    """
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, branch)
    return fork_checkout.commit(
        name="a-resolution-not-yet-pushed", content="only here\n"
    )


def test_a_branch_holding_commits_the_fork_lacks_is_left_as_it_is(
    fork_checkout: ForkCheckout,
):
    """
    Resetting the branch to the fork's copy would silently drop those commits.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name=fork_checkout.own_file(branch=StackBranch.PARENT),
        content="the parent moved\n",
    )
    unpublished = a_local_commit_never_published(fork_checkout, StackBranch.CHILD)
    before = fork_checkout.published_commit(
        remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
    )

    outcomes = restack(
        a_stack(fork_checkout, the_board()), fork_checkout.git, RecordingPullRequests()
    )

    child = next(outcome for outcome in outcomes if outcome.branch == StackBranch.CHILD)
    assert child.outcome == RestackOutcome.UNPUBLISHED_LOCAL_COMMITS
    assert fork_checkout.git.local_commit(branch=StackBranch.CHILD) == unpublished
    assert (
        fork_checkout.published_commit(
            remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
        )
        == before
    )


def test_a_branch_left_unpublished_is_left_where_it_was_locally(
    fork_checkout: ForkCheckout,
):
    """
    A restack that publishes nothing must leave no commit of its own behind, or the next
    pass would take it for somebody's unpublished work.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name=FixtureFile.CONTESTED,
        content="the parent's version\n",
    )
    fork_checkout.commit_on(
        branch=StackBranch.CHILD,
        name=FixtureFile.CONTESTED,
        content="the child's version\n",
    )
    fork_checkout.run_git(
        GitSubcommand.RESET,
        GitOption.QUIET,
        GitOption.HARD,
        f"{SymbolicReference.HEAD}~1",
    )
    behind = fork_checkout.run_git(GitSubcommand.REVISION_PARSE, StackBranch.CHILD)

    restack(
        a_stack(fork_checkout, the_board()), fork_checkout.git, RecordingPullRequests()
    )

    assert (
        fork_checkout.run_git(GitSubcommand.REVISION_PARSE, StackBranch.CHILD) == behind
    )


def test_a_branch_with_no_local_copy_gets_none_from_an_unpublished_restack(
    fork_checkout: ForkCheckout,
):
    """
    A branch with no local copy gets none from an unpublished restack.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name=FixtureFile.CONTESTED,
        content="the parent's version\n",
    )
    fork_checkout.commit_on(
        branch=StackBranch.CHILD,
        name=FixtureFile.CONTESTED,
        content="the child's version\n",
    )
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.DETACH)
    fork_checkout.run_git(
        GitSubcommand.BRANCH, GitOption.DELETE, GitOption.FORCE, StackBranch.CHILD
    )

    restack(
        a_stack(fork_checkout, the_board()), fork_checkout.git, RecordingPullRequests()
    )

    assert fork_checkout.git.local_commit(branch=StackBranch.CHILD) is None


# %% a branch another worktree has checked out


def a_worktree_on(
    fork_checkout: ForkCheckout, *, branch: str, path: Path
) -> GitCommandRunner:
    """
    Check a branch out in a worktree of its own, and leave it in the checkout.

    :param fork_checkout: The checkout to add the worktree to.
    :param branch: The branch to check out there.
    :param path: Where to add it.
    :return: The runner in the worktree.
    """
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.DETACH)
    fork_checkout.run_git(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        path.as_posix(),
        branch,
    )
    return GitCommandRunner(working_directory=path)


def test_a_restacked_branch_another_worktree_has_checked_out_stays_there(
    fork_checkout: ForkCheckout, tmp_path: Path
):
    """
    Moved under that worktree, the branch would show changes there nobody made.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT, name="a-later-file", content="the parent moved\n"
    )
    other = a_worktree_on(
        fork_checkout, branch=StackBranch.CHILD, path=tmp_path / "other"
    )
    before = other.commit_at(revision=UnresolvedRevision.head)

    outcomes = restack(
        a_stack(fork_checkout, the_board()), fork_checkout.git, RecordingPullRequests()
    )

    child = next(outcome for outcome in outcomes if outcome.branch == StackBranch.CHILD)
    assert child.outcome is RestackOutcome.PUSHED
    assert fork_checkout.commit_on_the_fork(branch=StackBranch.CHILD) == (
        child.pushed_commit
    )
    assert other.commit_at(revision=UnresolvedRevision.head) == before
    assert other.run(GitSubcommand.STATUS, GitOption.PORCELAIN) == ""


@NEEDS_SCRIPT_AS_EXECUTABLE
@pytest.mark.usefixtures("old_git")
def test_a_branch_another_worktree_rebases_stays_with_an_old_git(
    fork_checkout: ForkCheckout, tmp_path: Path
):
    """
    Git before 2.38 would move it, and the rebase put it back when it is done.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT, name="a-later-file", content="the parent moved\n"
    )
    other = a_worktree_on(
        fork_checkout, branch=StackBranch.CHILD, path=tmp_path / "other"
    )
    before = other.commit_at(revision=UnresolvedRevision.head)
    other.attempt(
        GitSubcommand.REBASE, GitOption.EXECUTE, "false", f"{SymbolicReference.HEAD}~1"
    )

    outcomes = restack(
        a_stack(fork_checkout, the_board()), fork_checkout.git, RecordingPullRequests()
    )

    child = next(outcome for outcome in outcomes if outcome.branch == StackBranch.CHILD)
    assert child.outcome is RestackOutcome.PUSHED
    assert fork_checkout.git.local_commit(branch=StackBranch.CHILD) == before


@pytest.mark.parametrize("labels", [[], [StackLabel.REBASE]], ids=["merge", "rebase"])
def test_a_branch_another_worktree_keeps_is_restacked_on_every_pass(
    fork_checkout: ForkCheckout, tmp_path: Path, labels: list[StackLabel]
):
    """
    What that worktree holds was published before the last pass rewrote it, so it is
    nothing the fork lacks.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT, name="a-later-file", content="the parent moved\n"
    )
    fork = RecordingPullRequests()
    board = the_board(labels=labels)
    restack(a_stack(fork_checkout, board), fork_checkout.git, fork)
    a_worktree_on(fork_checkout, branch=StackBranch.CHILD, path=tmp_path / "other")

    outcomes = []
    for content in ("the parent moved again\n", "the parent moved once more\n"):
        fork_checkout.commit_on(
            branch=StackBranch.PARENT, name="a-later-file", content=content
        )
        outcomes += restack(a_stack(fork_checkout, board), fork_checkout.git, fork)

    assert [
        outcome.outcome for outcome in outcomes if outcome.branch == StackBranch.CHILD
    ] == [RestackOutcome.PUSHED] * 2


@pytest.mark.parametrize("labels", [[], [StackLabel.REBASE]], ids=["merge", "rebase"])
def test_a_copy_left_in_another_worktree_is_reported_with_what_updates_it(
    fork_checkout: ForkCheckout, tmp_path: Path, labels: list[StackLabel]
):
    """
    The command updates it from what an earlier pass published as well.
    """
    a_parent_and_child(fork_checkout)
    other = a_worktree_on(
        fork_checkout, branch=StackBranch.CHILD, path=tmp_path / "other"
    )
    for content in ("the parent moved\n", "the parent moved again\n"):
        fork_checkout.commit_on(
            branch=StackBranch.PARENT, name="a-later-file", content=content
        )
        outcomes = restack(
            a_stack(fork_checkout, the_board(labels=labels)),
            fork_checkout.git,
            RecordingPullRequests(),
        )

    child = next(outcome for outcome in outcomes if outcome.branch == StackBranch.CHILD)
    assert child.unmoved_local_copy is not None
    assert (tmp_path / "other").as_posix() in child.unmoved_local_copy.reason
    other.run(*child.unmoved_local_copy.moving_command)
    assert other.commit_at(revision=UnresolvedRevision.head) == child.pushed_commit


def test_a_copy_left_for_a_worktree_that_is_gone_is_reported_with_the_way_out(
    fork_checkout: ForkCheckout, tmp_path: Path
):
    """
    Nobody can update the copy in a directory that is not there.
    """
    a_parent_and_child(fork_checkout)
    worktree = tmp_path / "other"
    a_worktree_on(fork_checkout, branch=StackBranch.CHILD, path=worktree)
    DirectoryTree(root=worktree).remove()
    fork_checkout.commit_on(
        branch=StackBranch.PARENT, name="a-later-file", content="the parent moved\n"
    )

    outcomes = restack(
        a_stack(fork_checkout, the_board()), fork_checkout.git, RecordingPullRequests()
    )

    child = next(outcome for outcome in outcomes if outcome.branch == StackBranch.CHILD)
    path = worktree.resolve().as_posix()
    assert child.unmoved_local_copy is not None
    assert child.unmoved_local_copy.reason == (
        f"it is checked out, rebased or bisected in '{path}'; only if '{path}' is gone for "
        f"good, free the branch with `git worktree remove --force --force {path}`"
    )


def test_a_commit_taken_off_the_fork_stays_on_the_local_copy(
    fork_checkout: ForkCheckout,
):
    """
    The fork's branch was once at that commit, yet the local copy may be all that still
    has it; the reported command keeps it on top of what was published.
    """
    a_parent_and_child(fork_checkout)
    taken_off = fork_checkout.commit_on(
        branch=StackBranch.CHILD, name="a-later-file", content="taken off the fork\n"
    )
    fork_checkout.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        GitOption.FORCE,
        RemoteName.ORIGIN,
        f"{SymbolicReference.HEAD}~1:{StackBranch.CHILD}",
    )
    fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name=fork_checkout.own_file(branch=StackBranch.PARENT),
        content="the parent moved\n",
    )

    outcomes = restack(
        a_stack(fork_checkout, the_board()), fork_checkout.git, RecordingPullRequests()
    )

    git = fork_checkout.git
    child = next(outcome for outcome in outcomes if outcome.branch == StackBranch.CHILD)
    assert git.local_commit(branch=StackBranch.CHILD) == taken_off
    assert child.unmoved_local_copy is not None
    git.run(*child.unmoved_local_copy.moving_command)
    assert (
        git.commit_at(
            revision=UnresolvedRevision(expression=f"{SymbolicReference.HEAD}~1")
        )
        == child.pushed_commit
    )
    assert (
        git.run(GitSubcommand.SHOW, f"{SymbolicReference.HEAD}:a-later-file")
        == "taken off the fork"
    )


def test_a_restacked_branch_moves_in_this_repository_too(fork_checkout: ForkCheckout):
    """
    A branch no worktree has checked out ends at what was published.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT, name="a-later-file", content="the parent moved\n"
    )

    outcomes = restack(
        a_stack(fork_checkout, the_board()), fork_checkout.git, RecordingPullRequests()
    )

    child = next(outcome for outcome in outcomes if outcome.branch == StackBranch.CHILD)
    assert child.pushed_commit is not None
    assert fork_checkout.git.local_commit(branch=StackBranch.CHILD) == (
        child.pushed_commit
    )


def test_a_branch_somebody_moves_during_the_push_stays_where_they_put_it(
    fork_checkout: ForkCheckout, monkeypatch: pytest.MonkeyPatch
):
    """
    What was published is on the fork, and what they put there may be nowhere else.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT, name="a-later-file", content="the parent moved\n"
    )
    theirs = fork_checkout.commit(name="their-file", content="theirs\n")
    work_in_another_worktree(
        monkeypatch,
        fork_checkout,
        during=ServerHook.PRE_RECEIVE,
        worktree=fork_checkout.project_root,
        command=f"branch --force {StackBranch.CHILD} {theirs}",
    )

    outcomes = restack(
        a_stack(
            fork_checkout,
            the_board(),
        ),
        fork_checkout.git,
        RecordingPullRequests(),
    )

    child = next(outcome for outcome in outcomes if outcome.branch == StackBranch.CHILD)
    assert child.outcome is RestackOutcome.PUSHED
    assert fork_checkout.git.local_commit(branch=StackBranch.CHILD) == theirs


def test_a_rebase_moves_no_other_branch_where_git_is_set_to(
    fork_checkout: ForkCheckout,
):
    """
    With ``rebase.updateRefs`` git moves every branch at a commit it rebases.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.run_git(GitSubcommand.BRANCH, "outside", StackBranch.CHILD)
    before = fork_checkout.git.commit_at(
        revision=UnresolvedRevision(expression="outside")
    )
    fork_checkout.run_git(
        GitSubcommand.CONFIGURATION, GitConfigurationKey.REBASE_MOVES_BRANCHES, "true"
    )
    fork_checkout.commit_on(
        branch=StackBranch.PARENT, name="a-later-file", content="the parent moved\n"
    )

    restack(
        a_stack(fork_checkout, the_board(labels=[StackLabel.REBASE])),
        fork_checkout.git,
        RecordingPullRequests(),
    )

    assert (
        fork_checkout.git.commit_at(revision=UnresolvedRevision(expression="outside"))
        == before
    )


def test_an_integration_stopped_before_it_began_is_not_reported_as_a_conflict(
    fork_checkout: ForkCheckout,
):
    """
    A merge exits non-zero for reasons that leave nothing conflicted at all - here a
    parent whose history shares no root with the branch. Reading any failure as a
    conflict labels a branch that merges perfectly well and sends its owner a report
    naming no files.
    """
    a_parent_and_child(fork_checkout)
    an_unrelated_history_on(fork_checkout, StackBranch.PARENT)
    before = fork_checkout.published_commit(
        remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
    )
    fork = RecordingPullRequests()

    outcomes = restack(a_stack(fork_checkout, the_board()), fork_checkout.git, fork)

    child = next(outcome for outcome in outcomes if outcome.branch == StackBranch.CHILD)
    assert child.outcome == RestackOutcome.INTEGRATION_FAILED
    assert child.conflicting_paths == ()
    assert "refusing to merge unrelated histories" in child.explanation
    assert fork.label_writes == []
    assert fork.comments == []
    assert child.reported_at is None
    assert (
        fork_checkout.published_commit(
            remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
        )
        == before
    )


def test_a_rebase_labelled_branch_is_rebased_rather_than_merged(
    fork_checkout: ForkCheckout,
):
    """
    The strategy is the only thing that authorises a force-push, so it has to come from
    the label rather than from the executor's own judgement.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name=fork_checkout.own_file(branch=StackBranch.PARENT),
        content="the parent moved\n",
    )

    outcomes = restack(
        a_stack(fork_checkout, the_board(labels=[StackLabel.REBASE])),
        fork_checkout.git,
        RecordingPullRequests(),
    )

    child = next(outcome for outcome in outcomes if outcome.branch == StackBranch.CHILD)
    assert child.strategy == IntegrationStrategy.REBASE
    assert child.outcome == RestackOutcome.PUSHED
    merges = fork_checkout.run_git(
        GitSubcommand.REVISION_LIST,
        GitOption.MERGE_COMMITS_ONLY,
        GitOption.COUNT,
        f"origin/{UPSTREAM_BASE}..origin/{StackBranch.CHILD}",
    )
    assert merges == "0"


def test_a_clone_following_only_the_base_publishes_a_rebased_branch(
    fork_checkout: ForkCheckout,
):
    """
    The rewrite is allowed by the commit the pass read, not by what a plain fetch of the
    clone refreshes.
    """
    a_parent_and_child(fork_checkout)
    parent_tip = fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name=fork_checkout.own_file(branch=StackBranch.PARENT),
        content="the parent moved\n",
    )
    fork_checkout.follow_only_the_base()

    outcomes = restack(
        a_stack(fork_checkout, the_board(labels=[StackLabel.REBASE])),
        fork_checkout.git,
        RecordingPullRequests(),
    )

    child = next(outcome for outcome in outcomes if outcome.branch == StackBranch.CHILD)
    assert child.outcome == RestackOutcome.PUSHED
    published = fork_checkout.commit_on_the_fork(branch=StackBranch.CHILD)
    assert fork_checkout.git.parents_of(revision=published) == (parent_tip,)


@dataclass(frozen=True, kw_only=True)
class PushFetchedDuringTheRebase(GitCommandRunner):
    """
    A runner beside which somebody else's commit reaches the fork, and a fetch of this
    clone, just after the child was rebased.
    """

    clone: ForkCheckout
    """
    The clone the other commit is pushed and fetched from.
    """

    def rebase(self, *, revision: Revision) -> GitCommandResult:
        """
        See :meth:`GitCommandRunner.rebase`.
        """
        rebased = super().rebase(revision=revision)
        published = f"{RemoteName.ORIGIN}/{StackBranch.CHILD}"
        pushed = self.clone.run_git(
            GitSubcommand.COMMIT_TREE,
            f"{published}{RevisionSuffix.TREE}",
            GitOption.PARENT,
            published,
            GitOption.MESSAGE,
            "pushed",
        )
        child = f"{ReferenceNamespace.BRANCHES}/{StackBranch.CHILD}"
        self.clone.run_git(
            RemoteSubcommand.PUSH,
            GitOption.QUIET,
            RemoteName.ORIGIN,
            f"{pushed}:{child}",
        )
        self.clone.run_git(
            RemoteSubcommand.FETCH,
            GitOption.QUIET,
            RemoteName.ORIGIN,
            f"+{child}:{ReferenceNamespace.REMOTE_BRANCHES}/{published}",
        )
        return rebased


def test_a_push_fetched_during_a_restack_is_not_overwritten(
    fork_checkout: ForkCheckout,
):
    """
    The push may replace the commit the restack started from and no later one, whatever
    another session of the clone fetches meanwhile.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name=fork_checkout.own_file(branch=StackBranch.PARENT),
        content="the parent moved\n",
    )

    outcomes = restack(
        a_stack(fork_checkout, the_board(labels=[StackLabel.REBASE])),
        PushFetchedDuringTheRebase(
            working_directory=fork_checkout.project_root, clone=fork_checkout
        ),
        RecordingPullRequests(),
    )

    child = next(outcome for outcome in outcomes if outcome.branch == StackBranch.CHILD)
    pushed = fork_checkout.commit_on_the_fork(branch=StackBranch.CHILD)
    assert (
        child.outcome,
        fork_checkout.run_git(
            GitSubcommand.LOG,
            GitOption.ONE_COMMIT,
            GitOption.SUBJECT_FORMAT,
            str(pushed),
        ),
    ) == (RestackOutcome.PUSH_REJECTED, "pushed")


def delete_the_base_file(fork_checkout: ForkCheckout) -> None:
    """
    :param fork_checkout: The checkout to publish the deletion on the base from.
    """
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, UPSTREAM_BASE)
    fork_checkout.run_git(
        GitSubcommand.REMOVE, GitOption.QUIET, FixtureFile.ON_THE_BASE
    )
    fork_checkout.run_git(
        GitSubcommand.COMMIT, GitOption.QUIET, GitOption.MESSAGE, "delete the file"
    )
    fork_checkout.run_git(
        RemoteSubcommand.PUSH, GitOption.QUIET, RemoteName.ORIGIN, UPSTREAM_BASE
    )


def a_shallow_clone_of_a_branch_cut_before_the_base_moved(
    fork_checkout: ForkCheckout, *, parent_directory: Path
) -> ForkCheckout:
    """
    :param fork_checkout: The checkout the fork is filled from.
    :param parent_directory: Where to make the clone.
    :return: A clone holding the base's last commit alone, and the parent branch, which
        was cut from the commit before it.
    """
    fork_checkout.commit_on(
        branch=UPSTREAM_BASE, name=FixtureFile.ON_THE_BASE, content="to be deleted\n"
    )
    fork_checkout.branch_from(name=StackBranch.PARENT, start_point=UPSTREAM_BASE)
    delete_the_base_file(fork_checkout)
    return a_clone(fork_checkout, depth=1, parent_directory=parent_directory)


def a_clone(
    fork_checkout: ForkCheckout, *, parent_directory: Path, depth: int | None = None
) -> ForkCheckout:
    """
    :param fork_checkout: The checkout whose fork is cloned.
    :param parent_directory: Where to make the clone.
    :param depth: How many of the base's last commits the clone holds, ``None`` for the
        whole history.
    :return: The clone, with the parent branch fetched; one with a *depth* follows only
        the base.
    """
    clone = replace(fork_checkout, project_root=parent_directory / "clone")
    fork_checkout.run_git(
        RemoteSubcommand.CLONE,
        GitOption.QUIET,
        *([] if depth is None else [f"--depth={depth}"]),
        f"--branch={UPSTREAM_BASE}",
        fork_checkout.fork_path.as_uri(),
        clone.project_root.as_posix(),
    )
    for setting, value in (
        (GitConfigurationKey.USER_NAME, "A"),
        (GitConfigurationKey.USER_EMAIL, "a@example.com"),
    ):
        clone.run_git(GitSubcommand.CONFIGURATION, setting, value)
    clone.git.fetch_tracked_branches(StackBranch.PARENT, remote=RemoteName.ORIGIN)
    return clone


def restack_the_rebased_parent(checkout: ForkCheckout) -> BranchOutcome:
    """
    :param checkout: The checkout to restack from.
    :return: What became of the parent branch, labelled to be rebased onto the base.
    """
    board = [
        replace(
            a_board_entry(
                StackPullRequestNumber.PARENT, StackBranch.PARENT, UPSTREAM_BASE
            ),
            labels=[StackLabel.REBASE],
        )
    ]
    (outcome,) = restack(
        a_stack(checkout, board), checkout.git, RecordingPullRequests()
    )
    return outcome


def restack_the_parent(checkout: ForkCheckout) -> BranchOutcome:
    """
    :param checkout: The checkout to restack from.
    :return: What became of the parent branch, the base merged into it.
    """
    board = [
        a_board_entry(StackPullRequestNumber.PARENT, StackBranch.PARENT, UPSTREAM_BASE)
    ]
    (outcome,) = restack(
        a_stack(checkout, board), checkout.git, RecordingPullRequests()
    )
    return outcome


def test_a_shallow_clone_without_the_common_commit_leaves_the_branch_as_published(
    fork_checkout: ForkCheckout, tmp_path: Path
):
    """
    Rebased without it, the branch would bring back the file the base deleted.
    """
    shallow = a_shallow_clone_of_a_branch_cut_before_the_base_moved(
        fork_checkout, parent_directory=tmp_path
    )
    published = fork_checkout.commit_on_the_fork(branch=StackBranch.PARENT)
    checked_out = shallow.run_git(GitSubcommand.REVISION_PARSE, SymbolicReference.HEAD)

    outcome = restack_the_rebased_parent(shallow)

    assert outcome.outcome is RestackOutcome.INTEGRATION_FAILED
    assert (
        fork_checkout.commit_on_the_fork(branch=StackBranch.PARENT),
        shallow.git.checked_out_branch(),
        shallow.run_git(GitSubcommand.REVISION_PARSE, SymbolicReference.HEAD),
        shallow.run_git(GitSubcommand.STATUS, GitOption.PORCELAIN),
        shallow.git.local_commit(branch=StackBranch.PARENT),
    ) == (published, UPSTREAM_BASE, checked_out, "", None)


def test_a_shallow_clone_restacks_once_the_advised_command_got_the_history(
    fork_checkout: ForkCheckout, tmp_path: Path
):
    """
    The explanation gives the command, and it is enough.
    """
    shallow = a_shallow_clone_of_a_branch_cut_before_the_base_moved(
        fork_checkout, parent_directory=tmp_path
    )
    advised = (RemoteSubcommand.FETCH, GitOption.UNSHALLOW, RemoteName.ORIGIN)
    assert " ".join(advised) in restack_the_rebased_parent(shallow).explanation

    shallow.run_git(*advised)

    assert restack_the_rebased_parent(shallow).outcome is RestackOutcome.PUSHED


def test_a_shallow_clone_with_a_common_commit_leaves_the_branch_as_published(
    fork_checkout: ForkCheckout, tmp_path: Path
):
    """
    A branch that merged the base shares a commit with it, while the clone may still
    lack what tells the base's older commits from the branch's own.
    """
    fork_checkout.commit_on(
        branch=UPSTREAM_BASE, name=FixtureFile.ON_THE_BASE, content="to be deleted\n"
    )
    fork_checkout.branch_from(name=StackBranch.PARENT, start_point=UPSTREAM_BASE)
    delete_the_base_file(fork_checkout)
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, StackBranch.PARENT)
    fork_checkout.run_git(
        GitSubcommand.MERGE, GitOption.QUIET, GitOption.NO_EDIT, UPSTREAM_BASE
    )
    fork_checkout.run_git(
        RemoteSubcommand.PUSH, GitOption.QUIET, RemoteName.ORIGIN, StackBranch.PARENT
    )
    fork_checkout.commit_on(
        branch=UPSTREAM_BASE,
        name=fork_checkout.own_file(branch=UPSTREAM_BASE),
        content="the base moved\n",
    )
    published = fork_checkout.commit_on_the_fork(branch=StackBranch.PARENT)
    shallow = a_clone(fork_checkout, depth=2, parent_directory=tmp_path)
    assert shallow.git.share_history(
        first=UnresolvedRevision(expression=f"{RemoteName.ORIGIN}/{UPSTREAM_BASE}"),
        second=UnresolvedRevision(
            expression=f"{RemoteName.ORIGIN}/{StackBranch.PARENT}"
        ),
    )

    outcome = restack_the_rebased_parent(shallow)

    assert outcome.outcome is RestackOutcome.INTEGRATION_FAILED
    assert fork_checkout.commit_on_the_fork(branch=StackBranch.PARENT) == published


def test_a_merge_in_a_shallow_clone_brings_back_nothing_the_base_deleted(
    fork_checkout: ForkCheckout, tmp_path: Path
):
    """
    The clone still sees an older common commit through a side branch, which git would
    merge from as if the deletion had never happened.
    """
    fork_checkout.run_git(
        GitSubcommand.BRANCH, GitOption.QUIET, "a-side", UPSTREAM_BASE
    )
    fork_checkout.commit_on(
        branch=UPSTREAM_BASE, name=FixtureFile.ON_THE_BASE, content="to be deleted\n"
    )
    fork_checkout.branch_from(name=StackBranch.PARENT, start_point=UPSTREAM_BASE)
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, UPSTREAM_BASE)
    fork_checkout.run_git(
        GitSubcommand.REMOVE, GitOption.QUIET, FixtureFile.ON_THE_BASE
    )
    fork_checkout.run_git(
        GitSubcommand.COMMIT, GitOption.QUIET, GitOption.MESSAGE, "delete the file"
    )
    fork_checkout.commit_on(
        branch="a-side", name=fork_checkout.own_file(branch="a-side"), content="side\n"
    )
    fork_checkout.commit_on(
        branch=UPSTREAM_BASE,
        name=fork_checkout.own_file(branch=UPSTREAM_BASE),
        content="the base moved\n",
    )
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, UPSTREAM_BASE)
    fork_checkout.run_git(
        GitSubcommand.MERGE, GitOption.QUIET, GitOption.NO_EDIT, "a-side"
    )
    fork_checkout.run_git(
        RemoteSubcommand.PUSH, GitOption.QUIET, RemoteName.ORIGIN, UPSTREAM_BASE
    )
    published = fork_checkout.commit_on_the_fork(branch=StackBranch.PARENT)
    shallow = a_clone(fork_checkout, depth=3, parent_directory=tmp_path)
    board = [
        a_board_entry(StackPullRequestNumber.PARENT, StackBranch.PARENT, UPSTREAM_BASE)
    ]
    assert shallow.git.share_history(
        first=UnresolvedRevision(expression=f"{RemoteName.ORIGIN}/{UPSTREAM_BASE}"),
        second=UnresolvedRevision(
            expression=f"{RemoteName.ORIGIN}/{StackBranch.PARENT}"
        ),
    )

    (refused,) = restack(a_stack(shallow, board), shallow.git, RecordingPullRequests())
    assert refused.outcome is RestackOutcome.INTEGRATION_FAILED
    assert fork_checkout.commit_on_the_fork(branch=StackBranch.PARENT) == published

    shallow.run_git(RemoteSubcommand.FETCH, GitOption.UNSHALLOW, RemoteName.ORIGIN)
    (pushed,) = restack(a_stack(shallow, board), shallow.git, RecordingPullRequests())
    assert pushed.outcome is RestackOutcome.PUSHED
    assert FixtureFile.ON_THE_BASE not in shallow.run_git(
        GitSubcommand.LIST_TREE, GitOption.NAME_ONLY, str(pushed.pushed_commit)
    )


def test_a_merge_of_branches_that_merged_each_other_keeps_a_file_one_restored(
    fork_checkout: ForkCheckout, tmp_path: Path
):
    """
    The branches share two last commits, which git merges first, from a common commit of
    their own that the clone lacks.
    """
    fork_checkout.commit_on(
        branch=UPSTREAM_BASE, name=FixtureFile.ON_THE_BASE, content="restored\n"
    )
    fork_checkout.branch_from(name=StackBranch.PARENT, start_point=UPSTREAM_BASE)
    first_of_the_branch = fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name=fork_checkout.own_file(branch=StackBranch.PARENT),
        content="the branch's own\n",
    )
    delete_the_base_file(fork_checkout)
    deletion = fork_checkout.run_git(GitSubcommand.REVISION_PARSE, UPSTREAM_BASE)
    fork_checkout.run_git(
        GitSubcommand.MERGE,
        GitOption.QUIET,
        GitOption.NO_EDIT,
        str(first_of_the_branch),
    )
    fork_checkout.commit_on(
        branch=UPSTREAM_BASE,
        name=fork_checkout.own_file(branch=UPSTREAM_BASE),
        content="the base moved\n",
    )
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, StackBranch.PARENT)
    fork_checkout.run_git(
        GitSubcommand.MERGE, GitOption.QUIET, GitOption.NO_EDIT, deletion
    )
    fork_checkout.commit_on(
        branch=StackBranch.PARENT, name=FixtureFile.ON_THE_BASE, content="restored\n"
    )
    published = fork_checkout.commit_on_the_fork(branch=StackBranch.PARENT)
    shallow = a_clone(fork_checkout, depth=3, parent_directory=tmp_path)

    refused = restack_the_parent(shallow)
    assert refused.outcome is RestackOutcome.INTEGRATION_FAILED
    assert fork_checkout.commit_on_the_fork(branch=StackBranch.PARENT) == published

    shallow.run_git(RemoteSubcommand.FETCH, GitOption.UNSHALLOW, RemoteName.ORIGIN)
    pushed = restack_the_parent(shallow)
    assert pushed.outcome is RestackOutcome.PUSHED
    assert FixtureFile.ON_THE_BASE in shallow.run_git(
        GitSubcommand.LIST_TREE, GitOption.NAME_ONLY, str(pushed.pushed_commit)
    )


def test_a_rebase_is_made_where_only_an_unrelated_branch_is_cut_off(
    fork_checkout: ForkCheckout, tmp_path: Path
):
    """
    The clone stays shallow whatever is fetched from the fork, which has no such commit.
    """
    fork_checkout.branch_from(name=StackBranch.PARENT, start_point=UPSTREAM_BASE)
    fork_checkout.commit_on(
        branch=UPSTREAM_BASE,
        name=fork_checkout.own_file(branch=UPSTREAM_BASE),
        content="the base moved\n",
    )
    fork_checkout.branch_from(name="notes", start_point=UPSTREAM_BASE)
    for content in ("first\n", "second\n"):
        fork_checkout.commit(name="a-note", content=content)
    fork_checkout.run_git(
        RemoteSubcommand.PUSH, GitOption.QUIET, RemoteName.UPSTREAM, "notes"
    )
    clone = a_clone(fork_checkout, parent_directory=tmp_path)
    clone.run_git(
        RemoteSubcommand.FETCH,
        GitOption.QUIET,
        GitOption.LATEST_COMMIT_ONLY,
        fork_checkout.upstream_path.as_uri(),
        "notes",
    )
    assert (
        clone.run_git(GitSubcommand.REVISION_PARSE, GitOption.IS_SHALLOW_REPOSITORY)
        == "true"
    )

    outcome = restack_the_rebased_parent(clone)

    assert outcome.outcome is RestackOutcome.PUSHED


def test_a_rebase_onto_a_base_sharing_no_commit_is_refused(
    fork_checkout: ForkCheckout,
):
    """
    A rebase would replay the branch's whole history onto the base.
    """
    a_parent_and_child(fork_checkout)
    an_unrelated_history_on(fork_checkout, StackBranch.PARENT)
    published = fork_checkout.commit_on_the_fork(branch=StackBranch.PARENT)

    outcome = restack_the_rebased_parent(fork_checkout)

    assert outcome.outcome is RestackOutcome.INTEGRATION_FAILED
    assert fork_checkout.commit_on_the_fork(branch=StackBranch.PARENT) == published


def test_a_restack_s_merge_is_not_replaced_from_a_common_commit_that_is_too_old(
    fork_checkout: ForkCheckout, tmp_path: Path
):
    """
    The clone holds what merging onto the last pass's merge needs, but beneath that
    merge it sees only an older common commit, from which a deleted file would come
    back.
    """
    fork_checkout.run_git(
        GitSubcommand.BRANCH, GitOption.QUIET, "a-side", UPSTREAM_BASE
    )
    fork_checkout.commit_on(
        branch=UPSTREAM_BASE, name=FixtureFile.ON_THE_BASE, content="to be deleted\n"
    )
    fork_checkout.branch_from(name=StackBranch.PARENT, start_point=UPSTREAM_BASE)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name=fork_checkout.own_file(branch=StackBranch.PARENT),
        content="the branch's own\n",
    )
    for content in ("the base moved\n", "and again\n"):
        fork_checkout.commit_on(
            branch=UPSTREAM_BASE,
            name=fork_checkout.own_file(branch=UPSTREAM_BASE),
            content=content,
        )
    fork_checkout.commit_on(
        branch="a-side", name=fork_checkout.own_file(branch="a-side"), content="side\n"
    )
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, UPSTREAM_BASE)
    fork_checkout.run_git(
        GitSubcommand.MERGE, GitOption.QUIET, GitOption.NO_EDIT, "a-side"
    )
    fork_checkout.run_git(
        RemoteSubcommand.PUSH, GitOption.QUIET, RemoteName.ORIGIN, UPSTREAM_BASE
    )
    first_merge = restack_the_parent(fork_checkout).pushed_commit
    delete_the_base_file(fork_checkout)
    shallow = a_clone(fork_checkout, depth=4, parent_directory=tmp_path)
    assert shallow.git.may_miss_a_common_commit(
        first=UnresolvedRevision(expression=f"{RemoteName.ORIGIN}/{UPSTREAM_BASE}"),
        second=UnresolvedRevision(expression=f"{first_merge}^1"),
    )

    pushed = restack_the_parent(shallow)

    assert pushed.outcome is RestackOutcome.PUSHED
    assert FixtureFile.ON_THE_BASE not in shallow.run_git(
        GitSubcommand.LIST_TREE, GitOption.NAME_ONLY, str(pushed.pushed_commit)
    )


def test_a_merge_in_a_shallow_clone_holding_the_common_commit_is_made(
    fork_checkout: ForkCheckout, tmp_path: Path
):
    """
    A clone cut off before the common commit misses nothing a merge needs.
    """
    fork_checkout.commit_on(
        branch=UPSTREAM_BASE, name=FixtureFile.ON_THE_BASE, content="shared\n"
    )
    fork_checkout.branch_from(name=StackBranch.PARENT, start_point=UPSTREAM_BASE)
    fork_checkout.commit_on(
        branch=UPSTREAM_BASE,
        name=fork_checkout.own_file(branch=UPSTREAM_BASE),
        content="the base moved\n",
    )
    shallow = a_clone(fork_checkout, depth=2, parent_directory=tmp_path)
    board = [
        a_board_entry(StackPullRequestNumber.PARENT, StackBranch.PARENT, UPSTREAM_BASE)
    ]

    (outcome,) = restack(a_stack(shallow, board), shallow.git, RecordingPullRequests())

    assert outcome.outcome is RestackOutcome.PUSHED


def test_a_local_copy_a_pass_creates_follows_the_fork_s_branch(
    fork_checkout: ForkCheckout,
):
    """
    Checked out later, it would otherwise have nothing to pull from or push to.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name=fork_checkout.own_file(branch=StackBranch.PARENT),
        content="the parent moved\n",
    )
    fork_checkout.run_git(
        GitSubcommand.BRANCH, GitOption.QUIET, GitOption.FORCE_DELETE, StackBranch.CHILD
    )

    restack(
        a_stack(fork_checkout, the_board()), fork_checkout.git, RecordingPullRequests()
    )

    followed = fork_checkout.run_git(
        GitSubcommand.REVISION_PARSE,
        GitOption.ABBREVIATED_REFERENCE,
        f"{StackBranch.CHILD}{RevisionSuffix.UPSTREAM_BRANCH}",
    )
    assert followed == f"{RemoteName.ORIGIN}/{StackBranch.CHILD}"


def test_a_local_copy_a_pass_moves_keeps_the_branch_it_follows(
    fork_checkout: ForkCheckout,
):
    """
    What a person's own copy follows is theirs to choose.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name=fork_checkout.own_file(branch=StackBranch.PARENT),
        content="the parent moved\n",
    )
    chosen = f"{RemoteName.ORIGIN}/{UPSTREAM_BASE}"
    fork_checkout.run_git(
        GitSubcommand.BRANCH, f"--set-upstream-to={chosen}", StackBranch.CHILD
    )

    restack(
        a_stack(fork_checkout, the_board()), fork_checkout.git, RecordingPullRequests()
    )

    followed = fork_checkout.run_git(
        GitSubcommand.REVISION_PARSE,
        GitOption.ABBREVIATED_REFERENCE,
        f"{StackBranch.CHILD}{RevisionSuffix.UPSTREAM_BRANCH}",
    )
    assert followed == chosen


def test_only_the_rebase_strategy_authorises_rewriting_published_history():
    """
    Forcing is decided in exactly one place, so that is where it is pinned - a test that
    a push happened cannot tell a fast-forward from an overwrite.
    """
    configuration = make_configuration()

    merging = ProposedPush.publishing(
        remote=configuration.fork_remote,
        branch="a-branch",
        strategy=IntegrationStrategy.MERGE,
    )
    rebasing = ProposedPush.publishing(
        remote=configuration.fork_remote,
        branch="a-branch",
        strategy=IntegrationStrategy.REBASE,
    )

    assert merging.lease is None
    assert rebasing.lease == PushLease()


def test_a_branch_that_moved_under_the_pass_is_incorporated_rather_than_overwritten(
    fork_checkout: ForkCheckout,
):
    """
    The integration starts from the branch's published tip, not from whatever this
    checkout last saw, so work pushed by somebody else survives the restack.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name=fork_checkout.own_file(branch=StackBranch.PARENT),
        content="the parent moved\n",
    )
    fork_checkout.run_git(
        GitSubcommand.CHECKOUT,
        GitOption.QUIET,
        GitOption.MOVE_AND_CHECK_OUT,
        "a-side-line",
        f"origin/{StackBranch.CHILD}",
    )
    somebody_else_s = fork_checkout.commit(
        name=FixtureFile.PUSHED_BY_SOMEBODY_ELSE, content="not ours\n"
    )
    fork_checkout.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        RemoteName.ORIGIN,
        f"a-side-line:{StackBranch.CHILD}",
    )
    fork_checkout.run_git(RemoteSubcommand.FETCH, GitOption.QUIET, RemoteName.ORIGIN)

    outcomes = restack(
        a_stack(fork_checkout, the_board()), fork_checkout.git, RecordingPullRequests()
    )

    child = next(outcome for outcome in outcomes if outcome.branch == StackBranch.CHILD)
    assert child.outcome == RestackOutcome.PUSHED
    assert fork_checkout.git.contains(
        candidate=somebody_else_s,
        descendant=UnresolvedRevision(expression=f"origin/{StackBranch.CHILD}"),
    )


def test_a_rebase_whose_lease_has_expired_is_rejected_rather_than_forced_through(
    fork_checkout: ForkCheckout,
):
    """
    The lease is what stops a rebase overwriting a push this pass never saw.

    Staleness is arranged by winding the remote-tracking ref and the checkout's own copy
    back, which is the state a concurrent push leaves this checkout in.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name=fork_checkout.own_file(branch=StackBranch.PARENT),
        content="the parent moved\n",
    )
    stale = fork_checkout.published_commit(
        remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
    )
    somebody_else_s = fork_checkout.commit_on(
        branch=StackBranch.CHILD,
        name=FixtureFile.PUSHED_BY_SOMEBODY_ELSE,
        content="not ours\n",
    )
    fork_checkout.run_git(
        GitSubcommand.UPDATE_REFERENCE,
        f"{ReferenceNamespace.REMOTE_BRANCHES}/origin/{StackBranch.CHILD}",
        str(stale),
    )
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.DETACH)
    fork_checkout.run_git(
        GitSubcommand.BRANCH, GitOption.FORCE, StackBranch.CHILD, str(stale)
    )

    outcomes = restack(
        a_stack(fork_checkout, the_board(labels=[StackLabel.REBASE])),
        fork_checkout.git,
        RecordingPullRequests(),
    )

    child = next(outcome for outcome in outcomes if outcome.branch == StackBranch.CHILD)
    assert child.outcome == RestackOutcome.PUSH_REJECTED
    assert fork_checkout.commit_on_the_fork(branch=StackBranch.CHILD) == somebody_else_s


def test_a_push_the_move_checks_refuse_is_not_made(fork_checkout: ForkCheckout):
    """
    A parent that has swallowed its own child would, once pushed, make the child an
    ancestor of its own base - which GitHub reads as the child having merged and closes
    its pull request. The refusal is asserted as its reason rather than as the sentence
    explaining it.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, StackBranch.PARENT)
    fork_checkout.run_git(
        GitSubcommand.MERGE, GitOption.QUIET, GitOption.NO_EDIT, StackBranch.CHILD
    )
    fork_checkout.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        RemoteName.ORIGIN,
        f"{StackBranch.PARENT}:{StackBranch.PARENT}",
    )
    fork_checkout.commit_on(
        branch=UPSTREAM_BASE, name=FixtureFile.ON_THE_BASE, content="the base moved\n"
    )
    before = fork_checkout.published_commit(
        remote=RemoteName.ORIGIN, branch=StackBranch.PARENT
    )

    outcomes = restack(
        a_stack(fork_checkout, the_board()), fork_checkout.git, RecordingPullRequests()
    )

    parent = next(
        outcome for outcome in outcomes if outcome.branch == StackBranch.PARENT
    )
    assert parent.outcome == RestackOutcome.REFUSED
    assert RefusalReason.FALSE_MERGE in parent.refusals
    assert (
        fork_checkout.published_commit(
            remote=RemoteName.ORIGIN, branch=StackBranch.PARENT
        )
        == before
    )


def assert_refused_as_a_false_merge(fork_checkout: ForkCheckout) -> None:
    """
    Restack the parent and child, and check the parent is refused and stays as
    published.

    :param fork_checkout: The checkout to restack from.
    """
    before = fork_checkout.commit_on_the_fork(branch=StackBranch.PARENT)

    outcomes = restack(
        a_stack(fork_checkout, the_board()), fork_checkout.git, RecordingPullRequests()
    )

    parent = next(
        outcome for outcome in outcomes if outcome.branch == StackBranch.PARENT
    )
    assert (parent.outcome, parent.refusals) == (
        RestackOutcome.REFUSED,
        (RefusalReason.FALSE_MERGE,),
    )
    assert fork_checkout.commit_on_the_fork(branch=StackBranch.PARENT) == before


def test_a_parent_taking_its_child_in_from_the_base_is_refused(
    fork_checkout: ForkCheckout,
):
    """
    Only what the restack is about to push holds the child, not the parent's local copy.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        RemoteName.ORIGIN,
        f"{StackBranch.CHILD}:{UPSTREAM_BASE}",
    )
    fork_checkout.run_git(RemoteSubcommand.FETCH, GitOption.QUIET, RemoteName.ORIGIN)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT, name="a-later-file", content="the parent moved\n"
    )

    assert_refused_as_a_false_merge(fork_checkout)


@pytest.mark.parametrize("has_local_copy", [True, False])
def test_a_published_parent_holding_its_child_is_refused_whatever_the_local_copy(
    fork_checkout: ForkCheckout, has_local_copy: bool
):
    """
    The local copy of the parent is behind the fork's, or there is none as in a fresh
    clone.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.run_git(
        GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.DETACH, StackBranch.PARENT
    )
    fork_checkout.run_git(
        GitSubcommand.MERGE,
        GitOption.QUIET,
        GitOption.NO_FAST_FORWARD,
        GitOption.NO_EDIT,
        StackBranch.CHILD,
    )
    fork_checkout.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        RemoteName.ORIGIN,
        f"{SymbolicReference.HEAD}:{StackBranch.PARENT}",
    )
    fork_checkout.commit_on(
        branch=UPSTREAM_BASE, name=FixtureFile.ON_THE_BASE, content="the base moved\n"
    )
    if not has_local_copy:
        fork_checkout.run_git(
            GitSubcommand.BRANCH, GitOption.DELETE, GitOption.FORCE, StackBranch.PARENT
        )

    assert_refused_as_a_false_merge(fork_checkout)


# %% restacking one subtree, for a fix just made below it


def a_stack_three_deep(fork_checkout: ForkCheckout) -> None:
    """
    Publish the parent on the base, the child on it and the grandchild above that,
    beside the branch cut straight from the base.

    :param fork_checkout: The checkout to build the branches in.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.branch_from(
        name=StackBranch.GRANDCHILD, start_point=StackBranch.CHILD
    )
    fork_checkout.branch_from(name=StackBranch.OFF_THE_CHAIN, start_point=UPSTREAM_BASE)


def the_deeper_board() -> list[PullRequest]:
    """
    :return: The four-branch board matching :func:`a_stack_three_deep`.
    """
    return the_board() + [
        PullRequest(
            number=42,
            branch_names=BaseAndHead(
                base=StackBranch.CHILD, head=StackBranch.GRANDCHILD
            ),
            draft=False,
            head_repository=PullRequestHeadRepository.FORK.value.full_name,
        ),
        PullRequest(
            number=43,
            branch_names=BaseAndHead(
                base=UPSTREAM_BASE, head=StackBranch.OFF_THE_CHAIN
            ),
            draft=False,
            head_repository=PullRequestHeadRepository.FORK.value.full_name,
        ),
    ]


def test_naming_a_branch_restacks_everything_stacked_on_it(
    fork_checkout: ForkCheckout,
):
    """
    Naming a branch restacks everything stacked on it.
    """
    a_stack_three_deep(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name=fork_checkout.own_file(branch=StackBranch.PARENT),
        content="the fix\n",
    )

    outcomes = restack(
        a_stack(fork_checkout, the_deeper_board()),
        fork_checkout.git,
        RecordingPullRequests(),
        stacked_on=StackBranch.PARENT,
    )

    assert [outcome.branch for outcome in outcomes] == [
        StackBranch.CHILD,
        StackBranch.GRANDCHILD,
    ]
    assert (
        fork_checkout.published_file(
            remote="origin",
            branch=StackBranch.GRANDCHILD,
            name=fork_checkout.own_file(branch=StackBranch.PARENT),
        )
        == "the fix\n"
    )


def test_a_clone_following_only_the_base_restacks_everything_stacked_on_a_branch(
    fork_checkout: ForkCheckout,
):
    """
    A branch is restacked onto what the same pass has just published of its parent.
    """
    a_stack_three_deep(fork_checkout)
    fix = fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name=fork_checkout.own_file(branch=StackBranch.PARENT),
        content="the fix\n",
    )
    fork_checkout.follow_only_the_base()

    restack(
        a_stack(fork_checkout, the_deeper_board()),
        fork_checkout.git,
        RecordingPullRequests(),
        stacked_on=StackBranch.PARENT,
    )

    assert fork_checkout.git.contains(
        candidate=fix,
        descendant=fork_checkout.commit_on_the_fork(branch=StackBranch.GRANDCHILD),
    )


def test_naming_a_branch_leaves_the_rest_of_the_board_where_it_was(
    fork_checkout: ForkCheckout,
):
    """
    Naming a branch leaves the rest of the board where it was.
    """
    a_stack_three_deep(fork_checkout)
    fork_checkout.commit_on(
        branch=UPSTREAM_BASE, name=FixtureFile.ON_THE_BASE, content="the base moved\n"
    )
    before = fork_checkout.published_commit(
        remote="origin", branch=StackBranch.OFF_THE_CHAIN
    )

    restack(
        a_stack(fork_checkout, the_deeper_board()),
        fork_checkout.git,
        RecordingPullRequests(),
        stacked_on=StackBranch.PARENT,
    )

    assert (
        fork_checkout.published_commit(
            remote="origin", branch=StackBranch.OFF_THE_CHAIN
        )
        == before
    )


def test_a_collision_with_the_fix_is_handed_back_rather_than_reported_to_its_owner(
    fork_checkout: ForkCheckout,
):
    """
    Whoever named the subtree is present and makes the parent-to-descendant judgement
    themselves, so the descendant is left unlabelled and its owner is not asked to
    resolve what the caller is about to.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT, name=FixtureFile.CONTESTED, content="the fix\n"
    )
    fork_checkout.commit_on(
        branch=StackBranch.CHILD,
        name=FixtureFile.CONTESTED,
        content="the child's version\n",
    )
    fork = RecordingPullRequests()

    outcomes = restack(
        a_stack(fork_checkout, the_board()),
        fork_checkout.git,
        fork,
        stacked_on=StackBranch.PARENT,
    )

    collision = outcomes[0]
    assert collision.branch == StackBranch.CHILD
    assert collision.parent == StackBranch.PARENT
    assert collision.outcome == RestackOutcome.CONFLICT
    assert collision.conflicting_paths == (FixtureFile.CONTESTED,)
    assert collision.reported_at is None
    assert fork.label_writes == []
    assert fork.comments == []


def test_a_branch_above_a_collision_is_reported_blocked_rather_than_up_to_date(
    fork_checkout: ForkCheckout,
):
    """
    The grandchild still holds the child's old tip, but not the parent's fix the child
    could not take, so calling it up to date would hide that it lacks the fix.
    """
    a_stack_three_deep(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT, name=FixtureFile.CONTESTED, content="the fix\n"
    )
    fork_checkout.commit_on(
        branch=StackBranch.CHILD,
        name=FixtureFile.CONTESTED,
        content="the child's version\n",
    )
    fork_checkout.run_git(
        GitSubcommand.CHECKOUT, GitOption.QUIET, StackBranch.GRANDCHILD
    )
    fork_checkout.run_git(
        GitSubcommand.MERGE, GitOption.QUIET, GitOption.NO_EDIT, StackBranch.CHILD
    )
    fork_checkout.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        RemoteName.ORIGIN,
        StackBranch.GRANDCHILD,
    )
    before = fork_checkout.published_commit(
        remote="origin", branch=StackBranch.GRANDCHILD
    )

    outcomes = restack(
        a_stack(fork_checkout, the_deeper_board()),
        fork_checkout.git,
        RecordingPullRequests(),
        stacked_on=StackBranch.PARENT,
    )

    grandchild = outcomes[1]
    assert grandchild.branch == StackBranch.GRANDCHILD
    assert grandchild.outcome == RestackOutcome.BLOCKED_BY_ANCESTOR
    assert grandchild.blocking_ancestor == StackBranch.CHILD
    assert (
        fork_checkout.published_commit(remote="origin", branch=StackBranch.GRANDCHILD)
        == before
    )


# %% a branch whose base reached nothing


def an_abandoned_base_and_its_child(fork_checkout: ForkCheckout) -> None:
    """
    Publish a branch on a base that reached neither the upstream nor any other branch.

    That is what a base whose own pull request closed without merging leaves behind: the
    ref is still there, the commits are in nothing, and only the child is on the board.

    :param fork_checkout: The checkout to build the branches in.
    """
    fork_checkout.branch_from(
        name=StackBranch.UNLANDED_ELSEWHERE, start_point=UPSTREAM_BASE
    )
    fork_checkout.branch_from(
        name=StackBranch.CHILD, start_point=StackBranch.UNLANDED_ELSEWHERE
    )


def the_board_with_an_abandoned_base(
    labels: list[str] | None = None, session: str | None = None
) -> list[PullRequest]:
    """
    :param labels: The labels the child's pull request carries.
    :param session: The session the child's description names.
    :return: A board carrying only the child, its base absent as a closed one would be.
    """
    return [
        replace(
            a_board_entry(
                StackPullRequestNumber.CHILD,
                StackBranch.CHILD,
                StackBranch.UNLANDED_ELSEWHERE,
            ),
            labels=labels or [],
            session=session,
        )
    ]


def test_a_branch_whose_base_reached_nothing_is_handed_back_to_its_owner(
    fork_checkout: ForkCheckout,
):
    """
    Merging that base every pass only keeps building on work nobody is going to land,
    and no rule can say what should replace it - only its owner can.
    """
    an_abandoned_base_and_its_child(fork_checkout)
    fork = RecordingPullRequests()

    outcomes = restack(
        a_stack(
            fork_checkout, the_board_with_an_abandoned_base(session=A_SESSION_LINK)
        ),
        fork_checkout.git,
        fork,
    )

    assert outcomes[0].outcome == RestackOutcome.PARENT_GONE
    assert fork.label_writes == [
        RecordedLabelWrite(
            pull_request_number=StackPullRequestNumber.CHILD,
            labels=(StackLabel.NEEDS_RESOLUTION.value,),
        )
    ]
    assert [comment.pull_request_number for comment in fork.comments] == [
        StackPullRequestNumber.CHILD
    ]
    assert outcomes[0].reported_at == (
        f"{PromotionSampleText.COMMENT_LINK_PREFIX}{len(fork.comments)}"
    )


def test_the_comment_on_a_branch_whose_base_reached_nothing_names_the_base_and_session(
    fork_checkout: ForkCheckout,
):
    """
    The comment on a branch whose base reached nothing names the base and session.
    """
    an_abandoned_base_and_its_child(fork_checkout)
    fork = RecordingPullRequests()

    restack(
        a_stack(
            fork_checkout, the_board_with_an_abandoned_base(session=A_SESSION_LINK)
        ),
        fork_checkout.git,
        fork,
    )

    assert StackBranch.UNLANDED_ELSEWHERE in fork.comments[0].body
    assert A_SESSION_LINK in fork.comments[0].body


def test_a_branch_whose_base_reached_nothing_publishes_nothing(
    fork_checkout: ForkCheckout,
):
    """
    A branch whose base reached nothing publishes nothing.
    """
    an_abandoned_base_and_its_child(fork_checkout)
    published = fork_checkout.commit_on_the_fork(branch=StackBranch.CHILD)

    restack(
        a_stack(fork_checkout, the_board_with_an_abandoned_base()),
        fork_checkout.git,
        RecordingPullRequests(),
    )

    assert fork_checkout.commit_on_the_fork(branch=StackBranch.CHILD) == published


def test_a_branch_already_handed_back_for_a_gone_base_is_not_reported_again(
    fork_checkout: ForkCheckout,
):
    """
    The label exists so a pass hands a branch back once rather than every run, and a
    gone base is no more resolvable on the second pass than the first.
    """
    an_abandoned_base_and_its_child(fork_checkout)
    fork = RecordingPullRequests(states={StackPullRequestNumber.CHILD: "dirty"})

    outcomes = restack(
        a_stack(
            fork_checkout,
            the_board_with_an_abandoned_base(labels=[StackLabel.NEEDS_RESOLUTION]),
        ),
        fork_checkout.git,
        fork,
    )

    assert outcomes[0].outcome == RestackOutcome.WITHHELD
    assert fork.comments == []


def test_a_branch_handed_back_for_a_gone_base_it_merges_into_is_not_reported_again(
    fork_checkout: ForkCheckout,
):
    """
    A branch merges cleanly into the base it was cut from, so GitHub finding no conflict
    does not mean its base leads somewhere again.
    """
    an_abandoned_base_and_its_child(fork_checkout)
    fork = RecordingPullRequests(
        states={StackPullRequestNumber.CHILD: MergeableState.CLEAN}
    )

    outcomes = [
        restack(
            a_stack(fork_checkout, the_board_with_an_abandoned_base(labels=labels)),
            fork_checkout.git,
            fork,
        )[0].outcome
        for labels in ([], [StackLabel.NEEDS_RESOLUTION])
    ]

    assert outcomes == [RestackOutcome.PARENT_GONE, RestackOutcome.WITHHELD]
    assert len(fork.label_writes) == 1
    assert len(fork.comments) == 1


@pytest.mark.parametrize("state", [MergeableState.CLEAN, MergeableState.UNKNOWN])
def test_a_branch_handed_back_for_a_conflict_is_told_that_its_base_is_gone(
    fork_checkout: ForkCheckout, state: MergeableState
):
    """
    The label does not say what the branch was handed back for, so its owner hears of
    the gone base unless a comment said so before.
    """
    an_abandoned_base_and_its_child(fork_checkout)
    fork = RecordingPullRequests(states={StackPullRequestNumber.CHILD: state})
    fork.add_comment(
        number=StackPullRequestNumber.CHILD,
        post=MaintenanceHandBackPost(
            addressed_to="its owner",
            needs_resolution="Integrating its base conflicts.",
            what_to_do="Merge the base.",
            conflicting_files="- `a-file`",
        ),
    )

    outcomes = restack(
        a_stack(
            fork_checkout,
            the_board_with_an_abandoned_base(labels=[StackLabel.NEEDS_RESOLUTION]),
        ),
        fork_checkout.git,
        fork,
    )

    assert outcomes[0].outcome == RestackOutcome.PARENT_GONE
    assert len(fork.comments) == 2


def test_naming_a_subtree_leaves_a_gone_base_to_the_caller(
    fork_checkout: ForkCheckout,
):
    """
    Naming a subtree leaves a gone base to the caller.
    """
    an_abandoned_base_and_its_child(fork_checkout)
    fork = RecordingPullRequests()

    outcomes = restack(
        a_stack(fork_checkout, the_board_with_an_abandoned_base()),
        fork_checkout.git,
        fork,
        stacked_on=StackBranch.UNLANDED_ELSEWHERE,
    )

    assert outcomes[0].outcome == RestackOutcome.PARENT_GONE
    assert outcomes[0].reported_at is None
    assert fork.label_writes == []
    assert fork.comments == []


def test_naming_a_subtree_names_a_gone_base_reported_before(
    fork_checkout: ForkCheckout,
):
    """
    The caller hears of the gone base, whoever a comment told of it before.
    """
    an_abandoned_base_and_its_child(fork_checkout)
    fork = RecordingPullRequests()

    outcomes = [
        restack(
            a_stack(fork_checkout, the_board_with_an_abandoned_base(labels=labels)),
            fork_checkout.git,
            fork,
            stacked_on=stacked_on,
        )[0].outcome
        for labels, stacked_on in (
            ([], None),
            ([StackLabel.NEEDS_RESOLUTION], StackBranch.UNLANDED_ELSEWHERE),
        )
    ]

    assert outcomes == [RestackOutcome.PARENT_GONE, RestackOutcome.PARENT_GONE]
    assert len(fork.comments) == 1


def test_naming_a_subtree_leaves_its_collisions_to_the_caller():
    """
    Naming a subtree leaves its collisions to the caller.
    """
    assert (
        type(ConflictResponse.chosen_for(stacked_on=StackBranch.PARENT))
        is LeaveItToTheCaller
    )


def test_a_whole_board_pass_tells_the_branch_owner_of_its_collisions():
    """
    A whole board pass tells the branch owner of its collisions.
    """
    assert type(ConflictResponse.chosen_for(stacked_on=None)) is TellTheBranchOwner


def test_the_restack_command_passes_the_subtree_it_was_given(
    fork_checkout: ForkCheckout,
):
    """
    The flag is what a session carrying a fix down its own stack invokes, so what it
    names has to reach the pass rather than only the parser.
    """
    a_stack_three_deep(fork_checkout)
    fork_checkout.commit_on(
        branch=UPSTREAM_BASE, name=FixtureFile.ON_THE_BASE, content="the base moved\n"
    )
    before = fork_checkout.published_commit(
        remote="origin", branch=StackBranch.OFF_THE_CHAIN
    )

    status = RestackCommand().run(
        maintenance=AlreadyResolvedPass.over(fork_checkout, the_deeper_board()),
        arguments=argparse.Namespace(stacked_on=StackBranch.PARENT),
    )

    assert status == StackExitCode.SUCCESS
    assert (
        fork_checkout.published_commit(
            remote="origin", branch=StackBranch.OFF_THE_CHAIN
        )
        == before
    )


def test_naming_a_branch_nothing_is_stacked_on_says_there_is_nothing_to_carry(
    fork_checkout: ForkCheckout, capsys: pytest.CaptureFixture[str]
):
    """
    Carrying a fix is run after every resolve, so a branch with no descendants is an
    answer the caller reads rather than silence.
    """
    a_parent_and_child(fork_checkout)

    status = RestackCommand().run(
        maintenance=AlreadyResolvedPass.over(fork_checkout, the_board()),
        arguments=argparse.Namespace(stacked_on=StackBranch.CHILD),
    )

    assert status == StackExitCode.SUCCESS
    assert capsys.readouterr().out.splitlines() == [
        RestackCommand.nothing_to_restack(stacked_on=StackBranch.CHILD)
    ]


# %% started by git itself


@pytest.mark.parametrize("start", GitStart)
def test_a_restack_leaves_the_worktree_git_started_it_in(
    fork_checkout: ForkCheckout, start: GitStart
):
    """
    The branches are switched in a temporary worktree, which works in its own
    repository.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name=fork_checkout.own_file(branch=StackBranch.PARENT),
        content="the parent moved\n",
    )
    worktree = add_linked_worktree(checkout=fork_checkout.project_root, branch="linked")
    linked = replace(fork_checkout, project_root=worktree)
    (worktree / "staged-file").touch()
    linked.run_git(GitSubcommand.ADD, "staged-file")
    before = CheckoutState.read(checkout=worktree)

    with start.start_this_process(checkout=worktree):
        outcomes = restack(
            a_stack(linked, the_board()), linked.git, RecordingPullRequests()
        )

    assert {outcome.branch: outcome.outcome for outcome in outcomes} == {
        StackBranch.PARENT: RestackOutcome.UP_TO_DATE,
        StackBranch.CHILD: RestackOutcome.PUSHED,
    }
    assert CheckoutState.read(checkout=worktree) == before
