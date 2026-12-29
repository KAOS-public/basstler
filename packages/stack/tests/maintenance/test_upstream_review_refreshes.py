"""
Tests for the refreshes of mirrored upstream reviews a maintenance pass asks for: which
pull requests it picks, and the refreshes it pushes to a scratch fork.
"""

from __future__ import annotations

import argparse
from dataclasses import replace

import pytest

from basstler.git.commands import IntegrationStrategy
from basstler.git.remote_branch import RemoteBranch
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.reference import ReferenceNamespace
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteSubcommand
from basstler.github.branch_pull_request import BranchPullRequest
from basstler.github.remote import GitHubRemote
from basstler.github.repository import PullRequestReference
from basstler.maintenance.commands import PushCommand, RestackCommand
from basstler.maintenance.restack_steps import BranchOutcome, RestackOutcome
from basstler.maintenance.upstream_pull_request_synchronization import (
    UpstreamPullRequestSynchronizationAction,
    UpstreamPullRequestSynchronizationChange,
)
from basstler.maintenance.upstream_review_refreshes import (
    UpstreamReviewRefreshSelection,
)
from basstler.stack.model import PullRequest
from basstler.upstream_reviews.action.branch import ActionBranch, ActionInstallation

from basstler_testing.constants.stack import RemoteName, StackBranch
from basstler_testing.fork_checkout import ForkCheckout
from basstler_testing.github.pull_request_samples import StackPullRequestNumber
from basstler_testing.maintenance.fork import (
    FixtureFile,
    a_parent_and_child,
    a_stack,
    the_board,
)
from .recorded_fork import AlreadyResolvedPass

UPSTREAM_PULL_REQUEST = 513
"""
The upstream pull request the child's branch was contributed as.
"""

BRANCH_OR_TAG = "v9.9.9"
"""
The release the fork's Action is installed at.
"""

CHILD = BranchPullRequest(
    branch=StackBranch.CHILD, pull_request_number=StackPullRequestNumber.CHILD
)
"""
The child's fork pull request, the one contributed upstream.
"""

# %% a board whose child is contributed


def a_board_with_the_child_contributed() -> list[PullRequest]:
    """:return: :func:`the_board`, the child's pull request carrying its upstream one."""
    parent, child = the_board()
    return [parent, replace(child, upstream_pull_request=UPSTREAM_PULL_REQUEST)]


def action_branch(fork_checkout: ForkCheckout) -> RemoteBranch[GitHubRemote]:
    """
    :return: The fork's Action branch, as the scratch checkout reaches it.
    """
    return RemoteBranch(
        repository=GitHubRemote(git=fork_checkout.git, location=RemoteName.ORIGIN),
        name=ActionBranch.NAME,
    )


def install_the_action(fork_checkout: ForkCheckout) -> None:
    """
    Install the fork's Action, mirror included, on the scratch fork.
    """
    ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(
        branch=action_branch(fork_checkout)
    )


def child_refresh_branch(fork_checkout: ForkCheckout) -> str:
    """
    :return: The branch a refresh of the child's fork pull request is pushed on.
    """
    fork = AlreadyResolvedPass.over(
        fork_checkout, the_board()
    ).configuration.fork_repository
    return ActionBranch.name_refresh_branch(
        fork_pull_request=PullRequestReference(
            repository=fork, number=CHILD.pull_request_number
        )
    )


def refresh_branches(fork_checkout: ForkCheckout) -> list[str]:
    """:return: Every refresh branch on the scratch fork."""
    listed = fork_checkout.run_git(
        RemoteSubcommand.LIST_REMOTE,
        GitOption.HEADS,
        RemoteName.ORIGIN,
        f"{ActionBranch.REFRESHES}/*",
    )
    return [
        line.split(f"{ReferenceNamespace.BRANCHES}/")[1] for line in listed.splitlines()
    ]


# %% choosing what to refresh


def test_only_a_pushed_branch_with_an_upstream_pull_request_is_picked(
    fork_checkout: ForkCheckout,
):
    """
    Only a pushed branch with an upstream pull request is picked.
    """
    a_parent_and_child(fork_checkout)
    selection = UpstreamReviewRefreshSelection(
        stack=a_stack(fork_checkout, a_board_with_the_child_contributed())
    )

    picked = selection.pushed(branches=[StackBranch.PARENT, StackBranch.CHILD])

    assert picked == [CHILD]


@pytest.mark.parametrize(
    ("outcome", "picked"),
    [
        (RestackOutcome.PUSHED, [CHILD]),
        (RestackOutcome.UP_TO_DATE, []),
        (RestackOutcome.CONFLICT, []),
        (RestackOutcome.WITHHELD, []),
    ],
)
def test_a_restacked_branch_is_picked_only_once_pushed(
    fork_checkout: ForkCheckout, outcome: RestackOutcome, picked: list
):
    """
    A restacked branch is picked only once pushed.
    """
    a_parent_and_child(fork_checkout)
    selection = UpstreamReviewRefreshSelection(
        stack=a_stack(fork_checkout, a_board_with_the_child_contributed())
    )
    restacked = BranchOutcome(
        branch=StackBranch.CHILD,
        parent=StackBranch.PARENT,
        strategy=IntegrationStrategy.MERGE,
        outcome=outcome,
    )

    assert selection.restacked(outcomes=[restacked]) == picked


@pytest.mark.parametrize(
    ("action", "picked"),
    [
        (UpstreamPullRequestSynchronizationAction.LABEL_ADDED, [CHILD]),
        (UpstreamPullRequestSynchronizationAction.LINK_WRITTEN, [CHILD]),
        (UpstreamPullRequestSynchronizationAction.LABEL_REMOVED, []),
        (UpstreamPullRequestSynchronizationAction.LINK_REMOVED, []),
    ],
)
def test_a_branch_is_picked_once_its_upstream_pull_request_is_found(
    action: UpstreamPullRequestSynchronizationAction, picked: list
):
    """
    A branch is picked once its upstream pull request is found.
    """
    change = UpstreamPullRequestSynchronizationChange(
        branch=CHILD.branch,
        pull_request_number=CHILD.pull_request_number,
        action=action,
    )

    assert UpstreamReviewRefreshSelection.contributed(changes=[change]) == picked


# %% pushing the refreshes


def test_the_pass_pushes_one_refresh_per_pull_request(fork_checkout: ForkCheckout):
    """
    The pass pushes one refresh per pull request.
    """
    a_parent_and_child(fork_checkout)
    install_the_action(fork_checkout)
    maintenance = AlreadyResolvedPass.over(
        fork_checkout, a_board_with_the_child_contributed()
    )

    refreshed = maintenance.refresh_upstream_reviews(pull_requests=[CHILD, CHILD])

    assert refreshed == (CHILD,)
    assert refresh_branches(fork_checkout) == [child_refresh_branch(fork_checkout)]


def test_a_fork_without_the_mirror_is_asked_for_no_refresh(
    fork_checkout: ForkCheckout,
):
    """
    A fork without the mirror is asked for no refresh.
    """
    a_parent_and_child(fork_checkout)
    maintenance = AlreadyResolvedPass.over(
        fork_checkout, a_board_with_the_child_contributed()
    )

    assert maintenance.refresh_upstream_reviews(pull_requests=[CHILD]) == ()
    assert refresh_branches(fork_checkout) == []


def test_a_project_without_an_upstream_is_asked_for_no_refresh(
    fork_checkout: ForkCheckout,
):
    """
    A project without an upstream is asked for no refresh.
    """
    a_parent_and_child(fork_checkout)
    install_the_action(fork_checkout)
    maintenance = AlreadyResolvedPass.over(
        fork_checkout, a_board_with_the_child_contributed()
    )
    without_upstream = replace(
        maintenance,
        configuration=replace(maintenance.configuration, upstream_repository=None),
    )

    assert without_upstream.refresh_upstream_reviews(pull_requests=[CHILD]) == ()
    assert refresh_branches(fork_checkout) == []


def test_pushing_a_contributed_branch_refreshes_its_upstream_review(
    fork_checkout: ForkCheckout,
):
    """
    Pushing a contributed branch refreshes its upstream review.
    """
    a_parent_and_child(fork_checkout)
    install_the_action(fork_checkout)
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, StackBranch.CHILD)
    fork_checkout.commit(name=FixtureFile.ON_THE_BASE, content="a fix\n")

    PushCommand().run(
        maintenance=AlreadyResolvedPass.over(
            fork_checkout, a_board_with_the_child_contributed()
        ),
        arguments=argparse.Namespace(),
    )

    assert refresh_branches(fork_checkout) == [child_refresh_branch(fork_checkout)]


def test_restacking_a_contributed_branch_refreshes_its_upstream_review(
    fork_checkout: ForkCheckout,
):
    """
    Restacking a contributed branch refreshes its upstream review.
    """
    a_parent_and_child(fork_checkout)
    install_the_action(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT, name=FixtureFile.ON_THE_BASE, content="moved\n"
    )

    RestackCommand().run(
        maintenance=AlreadyResolvedPass.over(
            fork_checkout, a_board_with_the_child_contributed()
        ),
        arguments=argparse.Namespace(stacked_on=None),
    )

    assert refresh_branches(fork_checkout) == [child_refresh_branch(fork_checkout)]


def test_a_fork_whose_action_branch_cannot_be_fetched_is_asked_for_no_refresh(
    fork_checkout: ForkCheckout,
):
    """
    The refresh is a by-product of the pass, so a fetch that fails leaves the comment as
    it was rather than ending the pass.
    """
    a_parent_and_child(fork_checkout)
    install_the_action(fork_checkout)
    fork_checkout.lock_reference(
        reference=str(action_branch(fork_checkout).local_reference)
    )
    maintenance = AlreadyResolvedPass.over(
        fork_checkout, a_board_with_the_child_contributed()
    )

    assert maintenance.refresh_upstream_reviews(pull_requests=[CHILD]) == ()
    assert refresh_branches(fork_checkout) == []
