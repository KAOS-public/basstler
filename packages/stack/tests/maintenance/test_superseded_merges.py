"""
Tests for keeping one merge of its parent per branch, however many passes the branch
waits through.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.git_vocabulary.configuration import GitConfigurationKey
from basstler.git_vocabulary.option import GitOption
from basstler.git.commands import (
    GitCommandRunner,
    IntegrationStrategy,
    ProposedPush,
    PushLease,
)
from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.reference import ReferenceNamespace
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteSubcommand
from basstler.maintenance.restack_procedure import restack
from basstler.maintenance.restack_steps import (
    BranchOutcome,
    RestackOutcome,
)
from basstler.stack.model import PullRequest

from basstler_testing.constants.stack import RemoteName, StackBranch
from basstler_testing.executable_stubs import NEEDS_SCRIPT_AS_EXECUTABLE
from basstler_testing.fork_checkout import UPSTREAM_BASE, ForkCheckout
from basstler_testing.github.pull_request_samples import StackPullRequestNumber
from basstler_testing.maintenance.fork import (
    a_board_entry,
    a_parent_and_child,
    a_stack,
    make_configuration,
    make_own_remote_configuration,
    the_board,
)
from .recorded_fork import RecordingPullRequests

# %% one merge per branch, however many passes it waits through


def restack_once(
    fork_checkout: ForkCheckout, board: list[PullRequest] | None = None
) -> dict[str, BranchOutcome]:
    """
    Run one restack over a freshly derived stack, as each pass does.

    :param fork_checkout: The checkout to restack.
    :param board: The board entries, the parent-and-child board when not given.
    :return: Every branch's outcome, by branch name.
    """
    outcomes = restack(
        a_stack(fork_checkout, board or the_board()),
        fork_checkout.git,
        RecordingPullRequests(),
    )
    return {outcome.branch: outcome for outcome in outcomes}


def merges_between(fork_checkout: ForkCheckout, parent: str, branch: str) -> int:
    """
    :param fork_checkout: The checkout to read the fork's branches from.
    :param parent: The branch the merges are counted against.
    :param branch: The branch whose own merges are counted.
    :return: How many merge commits the fork's *branch* holds that *parent* does not.
    """
    return int(
        fork_checkout.run_git(
            GitSubcommand.REVISION_LIST,
            GitOption.MERGE_COMMITS_ONLY,
            GitOption.COUNT,
            f"origin/{parent}..origin/{branch}",
        )
    )


def test_a_second_restack_replaces_the_merge_the_first_one_left(
    fork_checkout: ForkCheckout,
):
    """
    A second restack replaces the merge the first one left.
    """
    a_parent_and_child(fork_checkout)
    child_s_own = fork_checkout.published_commit(remote="origin", branch="a-child")
    fork_checkout.commit_on(
        branch="a-parent", name="a-parent-file", content="the parent moved\n"
    )
    restack_once(fork_checkout)
    first_merge = fork_checkout.published_commit(remote="origin", branch="a-child")
    parent_tip = fork_checkout.commit_on(
        branch="a-parent", name="a-parent-file", content="moved again\n"
    )

    child = restack_once(fork_checkout)["a-child"]

    assert child.outcome == RestackOutcome.PUSHED
    assert merges_between(fork_checkout, "a-parent", "a-child") == 1
    assert not fork_checkout.git.contains(
        candidate=first_merge,
        descendant=UnresolvedRevision(expression="origin/a-child"),
    )
    assert fork_checkout.git.contains(
        candidate=child_s_own,
        descendant=UnresolvedRevision(expression="origin/a-child"),
    )
    assert fork_checkout.git.contains(
        candidate=parent_tip,
        descendant=UnresolvedRevision(expression="origin/a-child"),
    )


def test_a_second_restack_replaces_the_merge_where_git_lists_the_merged_commits(
    fork_checkout: ForkCheckout,
):
    """
    A merge is still known as a restack's own where git is set to write the subjects of
    the merged commits into its message.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.git.run(
        GitSubcommand.CONFIGURATION, GitConfigurationKey.MERGE_LOG, "true"
    )
    for content in ("the parent moved\n", "moved again\n"):
        fork_checkout.commit_on(
            branch=StackBranch.PARENT,
            name=fork_checkout.own_file(branch=StackBranch.PARENT),
            content=content,
        )
        child = restack_once(fork_checkout)[StackBranch.CHILD]
        assert child.outcome is RestackOutcome.PUSHED

    assert merges_between(fork_checkout, StackBranch.PARENT, StackBranch.CHILD) == 1


def merge_tree_usage() -> str:
    """
    :return: What this git says ``git merge-tree`` takes.
    """
    asked = GitCommandRunner(working_directory=Path.cwd()).attempt(
        GitSubcommand.MERGE_TREE, GitOption.USAGE
    )
    return asked.output + asked.error_output


@pytest.mark.skipif(
    GitOption.WRITE_TREE not in merge_tree_usage(),
    reason="git before 2.38 cannot try a merge, so a pass never replaces one",
)
def test_a_clone_following_only_the_base_replaces_its_merge_on_every_pass(
    fork_checkout: ForkCheckout,
):
    """
    Each pass overwrites the merge the last one published, though a plain fetch of the
    clone never refreshes the branch.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.follow_only_the_base()

    for content in ("the parent moved\n", "moved again\n", "and again\n"):
        fork_checkout.commit_on(
            branch=StackBranch.PARENT,
            name=fork_checkout.own_file(branch=StackBranch.PARENT),
            content=content,
        )
        fork_checkout.git.fetch_tracked_branches(
            StackBranch.PARENT, StackBranch.CHILD, remote=RemoteName.ORIGIN
        )
        child = restack_once(fork_checkout)[StackBranch.CHILD]

        assert child.outcome == RestackOutcome.PUSHED
        assert child.pushed_commit == fork_checkout.commit_on_the_fork(
            branch=StackBranch.CHILD
        )
        assert merges_between(fork_checkout, StackBranch.PARENT, StackBranch.CHILD) == 1


def test_a_child_replaces_its_merge_of_a_parent_whose_own_merge_was_replaced(
    fork_checkout: ForkCheckout,
):
    """
    The child's earlier merge brought in a parent tip that the parent's own restack has
    since replaced, so it is no longer contained in the parent at all - yet everything it
    brought in still is.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=UPSTREAM_BASE, name="a-base-file", content="the base moved\n"
    )
    restack_once(fork_checkout)
    fork_checkout.commit_on(
        branch=UPSTREAM_BASE, name="a-base-file", content="the base moved again\n"
    )

    outcomes = restack_once(fork_checkout)

    assert outcomes["a-parent"].outcome == RestackOutcome.PUSHED
    assert outcomes["a-child"].outcome == RestackOutcome.PUSHED
    assert merges_between(fork_checkout, UPSTREAM_BASE, "a-parent") == 1
    assert merges_between(fork_checkout, "a-parent", "a-child") == 1


def test_a_second_restack_replaces_a_signed_merge_where_git_shows_signatures(
    fork_checkout: ForkCheckout, signed_commits_shown: None
):
    """
    What git says about a merge's signature is not read as part of its message.
    """
    a_parent_and_child(fork_checkout)
    for content in ("the parent moved\n", "moved again\n"):
        fork_checkout.commit_on(
            branch=StackBranch.PARENT,
            name=fork_checkout.own_file(branch=StackBranch.PARENT),
            content=content,
        )
        child = restack_once(fork_checkout)[StackBranch.CHILD]
        assert child.outcome is RestackOutcome.PUSHED

    assert merges_between(fork_checkout, StackBranch.PARENT, StackBranch.CHILD) == 1


def test_a_merge_carrying_a_change_of_its_own_is_kept(fork_checkout: ForkCheckout):
    """
    A merge whose content differs from what merging its parents produces holds somebody's
    own work - a conflict resolution, an edit made while merging - which no later merge
    would reproduce.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch="a-parent", name="a-parent-file", content="the parent moved\n"
    )
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, "a-child")
    fork_checkout.run_git(
        GitSubcommand.MERGE, GitOption.QUIET, GitOption.NO_COMMIT, "a-parent"
    )
    (fork_checkout.project_root / "a-child-file").write_text(
        "edited while merging\n", encoding="utf-8"
    )
    fork_checkout.run_git(
        GitSubcommand.COMMIT,
        GitOption.QUIET,
        GitOption.STAGE_TRACKED_CHANGES,
        GitOption.NO_EDIT,
    )
    fork_checkout.run_git(
        RemoteSubcommand.PUSH, GitOption.QUIET, RemoteName.ORIGIN, "a-child:a-child"
    )
    fork_checkout.run_git(RemoteSubcommand.FETCH, GitOption.QUIET, RemoteName.ORIGIN)
    own_merge = fork_checkout.published_commit(remote="origin", branch="a-child")
    fork_checkout.commit_on(
        branch="a-parent", name="a-parent-file", content="moved again\n"
    )

    child = restack_once(fork_checkout)["a-child"]

    assert child.outcome == RestackOutcome.PUSHED
    assert fork_checkout.git.contains(
        candidate=own_merge,
        descendant=UnresolvedRevision(expression="origin/a-child"),
    )


def test_a_merge_of_a_branch_the_parent_does_not_hold_is_kept(
    fork_checkout: ForkCheckout,
):
    """
    A merge of a branch the parent does not hold is kept.
    """
    a_parent_and_child(fork_checkout)
    sibling_s = fork_checkout.branch_from(name="a-sibling", start_point=UPSTREAM_BASE)
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, "a-child")
    fork_checkout.run_git(
        GitSubcommand.MERGE, GitOption.QUIET, GitOption.NO_EDIT, "a-sibling"
    )
    fork_checkout.run_git(
        RemoteSubcommand.PUSH, GitOption.QUIET, RemoteName.ORIGIN, "a-child:a-child"
    )
    fork_checkout.run_git(RemoteSubcommand.FETCH, GitOption.QUIET, RemoteName.ORIGIN)
    fork_checkout.commit_on(
        branch="a-parent", name="a-parent-file", content="the parent moved\n"
    )

    child = restack_once(fork_checkout)["a-child"]

    assert child.outcome == RestackOutcome.PUSHED
    assert fork_checkout.git.contains(
        candidate=sibling_s,
        descendant=UnresolvedRevision(expression="origin/a-child"),
    )


def test_a_merge_with_work_committed_on_top_of_it_is_kept(
    fork_checkout: ForkCheckout,
):
    """
    A merge with work committed on top of it is kept.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch="a-parent", name="a-parent-file", content="the parent moved\n"
    )
    restack_once(fork_checkout)
    first_merge = fork_checkout.published_commit(remote="origin", branch="a-child")
    fork_checkout.commit_on(
        branch="a-child", name="a-later-file", content="work after the merge\n"
    )
    fork_checkout.commit_on(
        branch="a-parent", name="a-parent-file", content="moved again\n"
    )

    child = restack_once(fork_checkout)["a-child"]

    assert child.outcome == RestackOutcome.PUSHED
    assert fork_checkout.git.contains(
        candidate=first_merge,
        descendant=UnresolvedRevision(expression="origin/a-child"),
    )


def test_a_replacement_that_conflicts_falls_back_to_merging_onto_the_tip(
    fork_checkout: ForkCheckout,
):
    """
    Replacing an earlier merge falls back to merging onto the tip when merging onto the
    branch's own commit would conflict where the restack did not.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch="a-parent", name="a-shared-file", content="the same change\n"
    )
    fork_checkout.commit_on(
        branch="a-child", name="a-shared-file", content="the same change\n"
    )
    restack_once(fork_checkout)
    first_merge = fork_checkout.published_commit(remote="origin", branch="a-child")
    fork_checkout.commit_on(
        branch="a-parent", name="a-shared-file", content="the parent changed it\n"
    )
    fork = RecordingPullRequests()

    outcomes = restack(a_stack(fork_checkout, the_board()), fork_checkout.git, fork)

    child = next(outcome for outcome in outcomes if outcome.branch == "a-child")
    assert child.outcome == RestackOutcome.PUSHED
    assert fork_checkout.git.contains(
        candidate=first_merge,
        descendant=UnresolvedRevision(expression="origin/a-child"),
    )
    assert fork.label_writes == []
    assert fork.comments == []


@NEEDS_SCRIPT_AS_EXECUTABLE
@pytest.mark.usefixtures("old_git")
def test_a_git_that_cannot_try_a_merge_keeps_it_and_restacks_onto_the_tip(
    fork_checkout: ForkCheckout,
):
    """
    Whether the merge is superseded is not known, which stops neither branch.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT, name="a-parent-file", content="the parent moved\n"
    )
    restack_once(fork_checkout)
    first_merge = fork_checkout.published_commit(
        remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
    )
    fork_checkout.commit_on(
        branch=StackBranch.PARENT, name="a-parent-file", content="it moved again\n"
    )
    fork_checkout.commit_on(
        branch=UPSTREAM_BASE, name="a-base-file", content="the base moved\n"
    )

    outcomes = restack_once(fork_checkout)

    assert {branch: outcome.outcome for branch, outcome in outcomes.items()} == {
        StackBranch.PARENT: RestackOutcome.PUSHED,
        StackBranch.CHILD: RestackOutcome.PUSHED,
    }
    for revision in (
        first_merge,
        UnresolvedRevision(expression=f"{RemoteName.ORIGIN}/{StackBranch.PARENT}"),
    ):
        assert fork_checkout.git.contains(
            candidate=revision,
            descendant=UnresolvedRevision(
                expression=f"{RemoteName.ORIGIN}/{StackBranch.CHILD}"
            ),
        )


def test_a_conflicting_replacement_falls_back_to_the_next_shallower_one(
    fork_checkout: ForkCheckout,
):
    """
    Merging onto the branch's own commit conflicts, as in
    :func:`test_a_replacement_that_conflicts_falls_back_to_merging_onto_the_tip`, but
    merging onto the first of the two superseded merges does not.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT, name="a-shared-file", content="the same change\n"
    )
    fork_checkout.commit_on(
        branch=StackBranch.CHILD, name="a-shared-file", content="the same change\n"
    )
    restack_once(fork_checkout)
    first_merge = fork_checkout.published_commit(
        remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
    )
    fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name="a-shared-file",
        content="the parent changed it\n",
    )
    restack_once(fork_checkout)
    second_merge = fork_checkout.published_commit(
        remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
    )
    fork_checkout.commit_on(
        branch=StackBranch.PARENT, name="a-parent-file", content="the parent moved\n"
    )

    child = restack_once(fork_checkout)[StackBranch.CHILD]

    assert child.outcome == RestackOutcome.PUSHED
    assert fork_checkout.git.contains(
        candidate=first_merge,
        descendant=UnresolvedRevision(
            expression=f"{RemoteName.ORIGIN}/{StackBranch.CHILD}"
        ),
    )
    assert not fork_checkout.git.contains(
        candidate=second_merge,
        descendant=UnresolvedRevision(
            expression=f"{RemoteName.ORIGIN}/{StackBranch.CHILD}"
        ),
    )


def test_a_reparented_branch_replaces_its_merge_of_the_former_parent(
    fork_checkout: ForkCheckout,
):
    """
    The child was cut from the parent, so once the parent's pull request is gone and the
    child is based on the base instead, its merge of the parent brought in nothing that
    the base and the child's own line do not already hold.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=UPSTREAM_BASE, name="a-base-file", content="the base moved\n"
    )
    restack_once(fork_checkout)
    merge_of_the_former_parent = fork_checkout.published_commit(
        remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
    )
    fork_checkout.commit_on(
        branch=UPSTREAM_BASE, name="a-base-file", content="the base moved again\n"
    )
    reparented = [
        a_board_entry(StackPullRequestNumber.CHILD, StackBranch.CHILD, UPSTREAM_BASE)
    ]

    child = restack_once(fork_checkout, reparented)[StackBranch.CHILD]

    assert child.outcome == RestackOutcome.PUSHED
    assert merges_between(fork_checkout, UPSTREAM_BASE, StackBranch.CHILD) == 1
    assert not fork_checkout.git.contains(
        candidate=merge_of_the_former_parent,
        descendant=UnresolvedRevision(
            expression=f"{RemoteName.ORIGIN}/{StackBranch.CHILD}"
        ),
    )


def test_a_merge_of_the_parent_made_by_hand_is_kept(fork_checkout: ForkCheckout):
    """
    A merge of the parent made by hand is kept.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT, name="a-parent-file", content="the parent moved\n"
    )
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, StackBranch.CHILD)
    fork_checkout.run_git(
        GitSubcommand.MERGE, GitOption.QUIET, GitOption.NO_EDIT, StackBranch.PARENT
    )
    fork_checkout.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        RemoteName.ORIGIN,
        f"{StackBranch.CHILD}:{StackBranch.CHILD}",
    )
    fork_checkout.run_git(RemoteSubcommand.FETCH, GitOption.QUIET, RemoteName.ORIGIN)
    hand_made_merge = fork_checkout.published_commit(
        remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
    )
    fork_checkout.commit_on(
        branch=StackBranch.PARENT, name="a-parent-file", content="moved again\n"
    )

    child = restack_once(fork_checkout)[StackBranch.CHILD]

    assert child.outcome == RestackOutcome.PUSHED
    assert fork_checkout.git.contains(
        candidate=hand_made_merge,
        descendant=UnresolvedRevision(
            expression=f"{RemoteName.ORIGIN}/{StackBranch.CHILD}"
        ),
    )


def test_a_hand_made_merge_reusing_a_restack_message_is_kept(
    fork_checkout: ForkCheckout,
):
    """
    A hand made merge reusing a restack message is kept.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT, name="a-parent-file", content="the parent moved\n"
    )
    restack_once(fork_checkout)
    restack_message = fork_checkout.run_git(
        GitSubcommand.LOG,
        GitOption.ONE_COMMIT,
        GitOption.FORMAT.join_value(value="%B"),
        f"{RemoteName.ORIGIN}/{StackBranch.CHILD}",
    )
    fork_checkout.commit_on(
        branch=StackBranch.PARENT, name="a-parent-file", content="moved again\n"
    )
    fork_checkout.run_git(
        GitSubcommand.CHECKOUT,
        GitOption.QUIET,
        GitOption.MOVE_AND_CHECK_OUT,
        StackBranch.CHILD,
        f"{RemoteName.ORIGIN}/{StackBranch.CHILD}",
    )
    fork_checkout.run_git(
        GitSubcommand.MERGE,
        GitOption.QUIET,
        GitOption.MESSAGE,
        restack_message,
        StackBranch.PARENT,
    )
    fork_checkout.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        RemoteName.ORIGIN,
        f"{StackBranch.CHILD}:{StackBranch.CHILD}",
    )
    fork_checkout.run_git(RemoteSubcommand.FETCH, GitOption.QUIET, RemoteName.ORIGIN)
    hand_made_merge = fork_checkout.published_commit(
        remote=RemoteName.ORIGIN, branch=StackBranch.CHILD
    )
    fork_checkout.commit_on(
        branch=StackBranch.PARENT, name="a-parent-file", content="and again\n"
    )

    child = restack_once(fork_checkout)[StackBranch.CHILD]

    assert child.outcome == RestackOutcome.PUSHED
    assert fork_checkout.git.contains(
        candidate=hand_made_merge,
        descendant=UnresolvedRevision(
            expression=f"{RemoteName.ORIGIN}/{StackBranch.CHILD}"
        ),
    )


def test_replacing_a_merge_never_overwrites_a_push_the_pass_did_not_see(
    fork_checkout: ForkCheckout,
):
    """
    Staleness is arranged by winding the remote-tracking ref back to the merge, which is
    the state a concurrent push leaves this checkout in.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch="a-parent", name="a-parent-file", content="the parent moved\n"
    )
    restack_once(fork_checkout)
    stale = fork_checkout.published_commit(remote="origin", branch="a-child")
    fork_checkout.run_git(
        GitSubcommand.CHECKOUT,
        GitOption.QUIET,
        GitOption.MOVE_AND_CHECK_OUT,
        "a-side-line",
        str(stale),
    )
    fork_checkout.commit_on(
        branch="a-parent", name="a-parent-file", content="moved again\n"
    )
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, "a-side-line")
    somebody_else_s = fork_checkout.commit(
        name="a-file-somebody-else-pushed", content="not ours\n"
    )
    fork_checkout.run_git(
        RemoteSubcommand.PUSH, GitOption.QUIET, RemoteName.ORIGIN, "a-side-line:a-child"
    )
    fork_checkout.run_git(
        GitSubcommand.UPDATE_REFERENCE,
        f"{ReferenceNamespace.REMOTE_BRANCHES}/origin/a-child",
        str(stale),
    )

    child = restack_once(fork_checkout)["a-child"]

    assert child.outcome == RestackOutcome.PUSH_REJECTED
    assert fork_checkout.commit_on_the_fork(branch="a-child") == somebody_else_s


def test_replacing_superseded_merges_authorises_rewriting_published_history():
    """
    A merge that replaces superseded merges is pushed with a lease.
    """
    replacing = ProposedPush.publishing(
        remote=make_configuration().fork_remote,
        branch="a-branch",
        strategy=IntegrationStrategy.MERGE,
        replaces_superseded_merges=True,
    )

    assert replacing.lease == PushLease()


# %% a repository naming no upstream


def test_a_branch_on_the_base_keeps_one_merge_of_it_with_no_upstream(
    fork_checkout: ForkCheckout,
):
    """
    With no upstream the base moves on the clone's own remote, and each pass that merges
    it in replaces the merge the pass before left.
    """
    fork_checkout.branch_from(name=StackBranch.PARENT, start_point=UPSTREAM_BASE)
    board = the_board()[:1]
    configuration = make_own_remote_configuration()
    fork_checkout.commit_on(
        branch=UPSTREAM_BASE, name="a-base-file", content="the base moved\n"
    )
    restack(
        a_stack(fork_checkout, board, configuration),
        fork_checkout.git,
        RecordingPullRequests(),
    )
    first_merge = fork_checkout.published_commit(
        remote=RemoteName.ORIGIN, branch=StackBranch.PARENT
    )
    base_tip = fork_checkout.commit_on(
        branch=UPSTREAM_BASE, name="a-base-file", content="moved again\n"
    )

    (parent,) = restack(
        a_stack(fork_checkout, board, configuration),
        fork_checkout.git,
        RecordingPullRequests(),
    )

    assert parent.outcome == RestackOutcome.PUSHED
    assert merges_between(fork_checkout, UPSTREAM_BASE, StackBranch.PARENT) == 1
    assert not fork_checkout.git.contains(
        candidate=first_merge,
        descendant=UnresolvedRevision(
            expression=f"{RemoteName.ORIGIN}/{StackBranch.PARENT}"
        ),
    )
    assert fork_checkout.git.contains(
        candidate=base_tip,
        descendant=UnresolvedRevision(
            expression=f"{RemoteName.ORIGIN}/{StackBranch.PARENT}"
        ),
    )
