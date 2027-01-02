"""
Tests for the stack derived from an in-memory board export: branch status, ordering,
promotion policy and the restack plan.

The data layer is injected - :meth:`Stack.build` takes a merged-branch predicate - so
none of these touch git or the network.
"""

from __future__ import annotations

import json
from collections.abc import Container
from pathlib import Path

import pytest

from basstler.git.base_and_head import BaseAndHead
from basstler.github.states import EARLIER_NOT_REPORTED_VALUE, CombinedCheckState
from basstler.stack.locations import StackStateLocation
from basstler.stack.exceptions import BaseBranchScopeError
from basstler.stack.model import (
    BoardKey,
    BranchStatus,
    PullRequest,
    RestackPlanEntry,
    Stack,
)
from basstler.git.commands import IntegrationStrategy
from basstler.text_file import TextFile

from basstler_testing.constants.stack import StackBranch, StackLabel
from .dataset import (
    StackRepository,
    StackSampleText,
    UpstreamPullRequestNumber,
    build,
    make_configuration,
)

# %% deriving a branch status


def test_merged_wins_over_everything():
    """
    Merged wins over everything.
    """
    assert (
        BranchStatus.derive(draft=True, merged=True, in_review=True)
        == BranchStatus.MERGED
    )


def test_in_review_beats_draft_flag():
    """
    In review beats draft flag.
    """
    assert (
        BranchStatus.derive(draft=True, merged=False, in_review=True)
        == BranchStatus.IN_REVIEW
    )


def test_undrafted_is_ready():
    """
    Undrafted is ready.
    """
    assert (
        BranchStatus.derive(draft=False, merged=False, in_review=False)
        == BranchStatus.READY
    )


def test_drafted_is_draft():
    """
    Drafted is draft.
    """
    assert (
        BranchStatus.derive(draft=True, merged=False, in_review=False)
        == BranchStatus.DRAFT
    )


# %% status from the export


def test_in_review_derived_from_the_open_upstream_pull_request():
    """
    In review derived from the open upstream pull request.
    """
    stack = build(
        [
            PullRequest(
                number=3,
                branch_names=BaseAndHead(
                    base=StackBranch.BASE, head=StackBranch.FEATURE
                ),
                draft=False,
                head_repository=StackRepository.FORK.value.full_name,
                upstream_pull_request=UpstreamPullRequestNumber.OPEN,
            )
        ]
    )
    assert stack.branches[0].status == BranchStatus.IN_REVIEW


def test_a_stale_in_review_label_without_an_upstream_pull_request_is_not_in_review():
    """
    A stale in review label without an upstream pull request is not in review.
    """
    stack = build(
        [
            PullRequest(
                number=3,
                branch_names=BaseAndHead(
                    base=StackBranch.BASE, head=StackBranch.FEATURE
                ),
                draft=False,
                labels=[StackLabel.IN_REVIEW],
                head_repository=StackRepository.FORK.value.full_name,
            )
        ]
    )
    assert stack.branches[0].status == BranchStatus.READY


def test_merged_derived_from_predicate_not_labels():
    """
    Merged derived from predicate not labels.
    """
    stack = build(
        [
            PullRequest(
                number=9,
                branch_names=BaseAndHead(
                    base=StackBranch.BASE, head=StackBranch.LANDED
                ),
                draft=False,
                labels=[],
                head_repository=StackRepository.FORK.value.full_name,
            )
        ],
        merged={StackBranch.LANDED},
    )
    assert stack.branches[0].status == BranchStatus.MERGED


def test_rebase_label_sets_strategy():
    """
    Rebase label sets strategy.
    """
    stack = build(
        [
            PullRequest(
                number=1,
                branch_names=BaseAndHead(
                    base=StackBranch.BASE, head=StackBranch.FEATURE
                ),
                draft=True,
                labels=[StackLabel.REBASE],
                head_repository=StackRepository.FORK.value.full_name,
            )
        ]
    )
    assert stack.branches[0].strategy == IntegrationStrategy.REBASE
    stack = build(
        [
            PullRequest(
                number=1,
                branch_names=BaseAndHead(
                    base=StackBranch.BASE, head=StackBranch.FEATURE
                ),
                draft=True,
                labels=[],
                head_repository=StackRepository.FORK.value.full_name,
            )
        ]
    )
    assert stack.branches[0].strategy == IntegrationStrategy.MERGE


# %% ordering: parent before child, even when declared out of order


def test_order_places_parent_before_child():
    """
    Order places parent before child.
    """
    pull_requests = [
        PullRequest(
            number=3,
            branch_names=BaseAndHead(base=StackBranch.PARENT, head=StackBranch.CHILD),
            draft=True,
            head_repository=StackRepository.FORK.value.full_name,
        ),
        PullRequest(
            number=2,
            branch_names=BaseAndHead(base=StackBranch.BASE, head=StackBranch.PARENT),
            draft=True,
            head_repository=StackRepository.FORK.value.full_name,
        ),
    ]
    names = [branch.name for branch in build(pull_requests).ordered()]
    assert names.index(StackBranch.PARENT) < names.index(StackBranch.CHILD)


# %% promotion policy - simplified: every ready, unblocked branch, no cap or turn order


def test_promotes_ready_root():
    """
    Promotes ready root.
    """
    pull_requests = [
        PullRequest(
            number=11,
            branch_names=BaseAndHead(base=StackBranch.BASE, head=StackBranch.FEATURE),
            draft=False,
            head_repository=StackRepository.FORK.value.full_name,
        )
    ]
    assert [branch.name for branch in build(pull_requests).promotion_order()] == [
        StackBranch.FEATURE
    ]


def test_nothing_promotes_when_all_draft():
    """
    Nothing promotes when all draft.
    """
    pull_requests = [
        PullRequest(
            number=5,
            branch_names=BaseAndHead(
                base=StackBranch.BASE, head=StackBranch.WORK_IN_PROGRESS
            ),
            draft=True,
            head_repository=StackRepository.FORK.value.full_name,
        )
    ]
    assert build(pull_requests).promotion_order() == []


def test_ready_child_blocked_until_parent_lands():
    """
    Ready child blocked until parent lands.
    """
    pull_requests = [
        PullRequest(
            number=1,
            branch_names=BaseAndHead(base=StackBranch.BASE, head=StackBranch.PARENT),
            draft=True,
            head_repository=StackRepository.FORK.value.full_name,
        ),  # still draft, not upstream
        PullRequest(
            number=2,
            branch_names=BaseAndHead(base=StackBranch.PARENT, head=StackBranch.CHILD),
            draft=False,
            head_repository=StackRepository.FORK.value.full_name,
        ),  # approved but parent hasn't landed
    ]
    assert build(pull_requests).promotion_order() == []


def test_child_blocked_while_parent_is_only_in_review():
    """
    Child blocked while parent is only in review.
    """
    pull_requests = [
        PullRequest(
            number=1,
            branch_names=BaseAndHead(base=StackBranch.BASE, head=StackBranch.PARENT),
            draft=False,
            head_repository=StackRepository.FORK.value.full_name,
            upstream_pull_request=UpstreamPullRequestNumber.OPEN,
        ),
        PullRequest(
            number=2,
            branch_names=BaseAndHead(base=StackBranch.PARENT, head=StackBranch.CHILD),
            draft=False,
            head_repository=StackRepository.FORK.value.full_name,
        ),
    ]
    assert build(pull_requests).promotion_order() == []


def test_child_promotable_once_parent_merged():
    """
    Child promotable once parent merged.
    """
    pull_requests = [
        PullRequest(
            number=1,
            branch_names=BaseAndHead(base=StackBranch.BASE, head=StackBranch.PARENT),
            draft=False,
            head_repository=StackRepository.FORK.value.full_name,
        ),
        PullRequest(
            number=2,
            branch_names=BaseAndHead(base=StackBranch.PARENT, head=StackBranch.CHILD),
            draft=False,
            head_repository=StackRepository.FORK.value.full_name,
        ),
    ]
    promotable = build(pull_requests, merged={StackBranch.PARENT}).promotion_order()
    assert [branch.name for branch in promotable] == [StackBranch.CHILD]


def test_promotion_order_includes_every_ready_unblocked_branch_in_dependency_order():
    """
    Promotion order includes every ready unblocked branch in dependency order.
    """
    # two independent ready roots plus one ready child whose own parent has not yet
    # reached review - all ready roots promote together (no cap), the blocked child does
    # not.
    pull_requests = [
        PullRequest(
            number=1,
            branch_names=BaseAndHead(
                base=StackBranch.BASE, head=StackBranch.FIRST_ROOT
            ),
            draft=False,
            head_repository=StackRepository.FORK.value.full_name,
        ),
        PullRequest(
            number=2,
            branch_names=BaseAndHead(
                base=StackBranch.FIRST_ROOT, head=StackBranch.CHILD_OF_FIRST_ROOT
            ),
            draft=False,
            head_repository=StackRepository.FORK.value.full_name,
        ),  # its parent is only ready
        PullRequest(
            number=3,
            branch_names=BaseAndHead(
                base=StackBranch.BASE, head=StackBranch.SECOND_ROOT
            ),
            draft=False,
            head_repository=StackRepository.FORK.value.full_name,
        ),
    ]
    names = [branch.name for branch in build(pull_requests).promotion_order()]
    assert names == [StackBranch.FIRST_ROOT, StackBranch.SECOND_ROOT]


def test_promotion_order_withholds_a_branch_delegated_for_conflict_resolution():
    """
    Promotion order withholds a branch delegated for conflict resolution.
    """
    # a branch a maintenance pass delegated (needs-resolution) is stuck mid-restack, so it must
    # not be promoted even though it is otherwise ready and unblocked.
    pull_requests = [
        PullRequest(
            number=1,
            branch_names=BaseAndHead(base=StackBranch.BASE, head=StackBranch.STUCK),
            draft=False,
            labels=[StackLabel.NEEDS_RESOLUTION],
            head_repository=StackRepository.FORK.value.full_name,
        ),
        PullRequest(
            number=2,
            branch_names=BaseAndHead(base=StackBranch.BASE, head=StackBranch.FINE),
            draft=False,
            head_repository=StackRepository.FORK.value.full_name,
        ),
    ]
    names = [branch.name for branch in build(pull_requests).promotion_order()]
    assert names == [StackBranch.FINE]


def test_check_state_and_session_carried_onto_branch():
    """
    Check state and session carried onto branch.
    """
    stack = build(
        [
            PullRequest(
                number=11,
                branch_names=BaseAndHead(
                    base=StackBranch.BASE, head=StackBranch.FEATURE
                ),
                draft=False,
                check_state=CombinedCheckState.FAILURE,
                session=StackSampleText.SESSION_LINK,
                head_repository=StackRepository.FORK.value.full_name,
            )
        ]
    )
    assert stack.branches[0].check_state is CombinedCheckState.FAILURE
    assert stack.branches[0].session == StackSampleText.SESSION_LINK


def a_ready_branch_whose_checks_reached(check_state: CombinedCheckState) -> PullRequest:
    """
    :param check_state: The verdict over the branch's checks.
    :return: An approved branch on the base, otherwise promotable.
    """
    return PullRequest(
        number=1,
        branch_names=BaseAndHead(base=StackBranch.BASE, head=StackBranch.FEATURE),
        draft=False,
        check_state=check_state,
        head_repository=StackRepository.FORK.value.full_name,
    )


def test_failing_checks_withhold_a_branch_from_promotion():
    """
    Failing checks withhold a branch from promotion.
    """
    stack = build(
        [
            a_ready_branch_whose_checks_reached(state)
            for state in (CombinedCheckState.FAILURE, CombinedCheckState.ERROR)
        ]
    )
    assert stack.promotion_order() == []


def test_checks_that_have_not_failed_leave_a_branch_promotable():
    """
    Checks that have not failed leave a branch promotable.
    """
    for state in (
        CombinedCheckState.NOT_REPORTED,
        CombinedCheckState.SUCCESS,
        CombinedCheckState.PENDING,
        CombinedCheckState.EXPECTED,
    ):
        stack = build([a_ready_branch_whose_checks_reached(state)])
        assert [branch.name for branch in stack.promotion_order()] == [
            StackBranch.FEATURE
        ], state


def test_only_branches_promotion_would_otherwise_take_count_as_held_by_their_checks():
    """
    Only branches promotion would otherwise take count as held by their checks.
    """
    stack = build(
        [
            a_ready_branch_whose_checks_reached(CombinedCheckState.FAILURE),
            PullRequest(
                number=2,
                branch_names=BaseAndHead(
                    base=StackBranch.FEATURE, head=StackBranch.CHILD
                ),
                draft=False,
                check_state=CombinedCheckState.FAILURE,
                head_repository=StackRepository.FORK.value.full_name,
            ),
            PullRequest(
                number=3,
                branch_names=BaseAndHead(
                    base=StackBranch.BASE, head=StackBranch.PARSER
                ),
                draft=True,
                check_state=CombinedCheckState.FAILURE,
                head_repository=StackRepository.FORK.value.full_name,
            ),
        ]
    )

    assert [branch.name for branch in stack.withheld_by_failing_checks()] == [
        StackBranch.FEATURE
    ]


@pytest.mark.parametrize(
    "state", [CombinedCheckState.PENDING, CombinedCheckState.NOT_REPORTED]
)
def test_the_board_reads_the_check_state_back_as_its_verdict(
    tmp_path: Path, state: CombinedCheckState
):
    """
    The board reads the check state back as its verdict.
    """
    written = a_ready_branch_whose_checks_reached(state)
    board = tmp_path / StackStateLocation.BOARD.name
    TextFile(path=board).write(
        text=json.dumps({BoardKey.PULL_REQUESTS: [written.to_board_entry()]})
    )

    assert PullRequest.read_board(path=board) == [written]


def test_a_board_an_earlier_release_wrote_is_still_read(tmp_path: Path):
    """
    Earlier releases wrote another word for a head no check tested.
    """
    untested = a_ready_branch_whose_checks_reached(CombinedCheckState.NOT_REPORTED)
    written = {**untested.to_board_entry(), "check_state": EARLIER_NOT_REPORTED_VALUE}
    board = tmp_path / StackStateLocation.BOARD.name
    TextFile(path=board).write(text=json.dumps({BoardKey.PULL_REQUESTS: [written]}))

    assert PullRequest.read_board(path=board) == [untested]


# %% restack plan


def test_restack_plan_excludes_merged_only():
    """
    Restack plan excludes merged only.
    """
    pull_requests = [
        PullRequest(
            number=1,
            branch_names=BaseAndHead(base=StackBranch.BASE, head=StackBranch.LANDED),
            draft=False,
            head_repository=StackRepository.FORK.value.full_name,
        ),
        PullRequest(
            number=2,
            branch_names=BaseAndHead(
                base=StackBranch.BASE, head=StackBranch.UNDER_REVIEW
            ),
            draft=False,
            head_repository=StackRepository.FORK.value.full_name,
            upstream_pull_request=UpstreamPullRequestNumber.OPEN,
        ),
        PullRequest(
            number=3,
            branch_names=BaseAndHead(
                base=StackBranch.UNDER_REVIEW, head=StackBranch.WORK_IN_PROGRESS
            ),
            draft=True,
            head_repository=StackRepository.FORK.value.full_name,
        ),
    ]
    plan = build(pull_requests, merged={StackBranch.LANDED}).restack_plan()
    names = [entry.branch for entry in plan]
    assert StackBranch.LANDED not in names
    assert names == [
        StackBranch.UNDER_REVIEW,
        StackBranch.WORK_IN_PROGRESS,
    ]  # in-review included, parent before child


def test_restack_plan_carries_parent_and_strategy():
    """
    Restack plan carries parent and strategy.
    """
    pull_requests = [
        PullRequest(
            number=2,
            branch_names=BaseAndHead(
                base=StackBranch.OFF_BOARD_PARENT, head=StackBranch.WORK_IN_PROGRESS
            ),
            draft=True,
            labels=[StackLabel.REBASE],
            head_repository=StackRepository.FORK.value.full_name,
        )
    ]
    plan = build(pull_requests).restack_plan()
    assert plan == [
        RestackPlanEntry(
            branch=StackBranch.WORK_IN_PROGRESS,
            parent=StackBranch.OFF_BOARD_PARENT,
            strategy=IntegrationStrategy.REBASE,
        )
    ]


def test_restack_plan_reparents_child_of_merged_parent_onto_base():
    """
    Restack plan reparents child of merged parent onto base.
    """
    # parent merged into main -> its commits are in the base, so the child is reparented
    # onto main (the maintenance skill mirrors this by retargeting the child PR's base on GitHub).
    pull_requests = [
        PullRequest(
            number=1,
            branch_names=BaseAndHead(base=StackBranch.BASE, head=StackBranch.PARENT),
            draft=False,
            head_repository=StackRepository.FORK.value.full_name,
        ),
        PullRequest(
            number=2,
            branch_names=BaseAndHead(base=StackBranch.PARENT, head=StackBranch.CHILD),
            draft=False,
            head_repository=StackRepository.FORK.value.full_name,
        ),
    ]
    plan = build(pull_requests, merged={StackBranch.PARENT}).restack_plan()
    assert plan == [
        RestackPlanEntry(
            branch=StackBranch.CHILD,
            parent=StackBranch.BASE,
            strategy=IntegrationStrategy.MERGE,
        )
    ]


# %% what is stacked on one branch


def a_three_deep_stack(
    merged: Container[str] = frozenset(), rebasing: Container[str] = frozenset()
):
    """
    :param merged: Which of its branches have already landed upstream.
    :param rebasing: Which of them carry the label authorising a rebase.
    :return: The chain of three, beside the branch cut from the base.
    """
    configuration = make_configuration()

    def pull_request(number: int, branch: StackBranch, parent: str) -> PullRequest:
        """:return: The draft pull request *number*, of *branch* onto *parent*."""
        return PullRequest(
            number=number,
            branch_names=BaseAndHead(base=parent, head=branch),
            draft=True,
            labels=[configuration.rebase_label] if branch in rebasing else [],
            head_repository=StackRepository.FORK.value.full_name,
        )

    return build(
        [
            pull_request(1, StackBranch.PARENT, configuration.upstream_base),
            pull_request(2, StackBranch.CHILD, StackBranch.PARENT),
            pull_request(3, StackBranch.GRANDCHILD, StackBranch.CHILD),
            pull_request(4, StackBranch.OFF_THE_CHAIN, configuration.upstream_base),
        ],
        merged,
    )


def test_every_branch_along_the_chain_is_stacked_on_the_named_one():
    """
    Every branch along the chain is stacked on the named one.
    """
    stacked = a_three_deep_stack().branches_stacked_on(branch_name=StackBranch.PARENT)
    assert [branch.name for branch in stacked] == [
        StackBranch.CHILD,
        StackBranch.GRANDCHILD,
    ]


def test_the_named_branch_is_not_stacked_on_itself():
    """
    The named branch is not stacked on itself.
    """
    stacked = a_three_deep_stack().branches_stacked_on(branch_name=StackBranch.PARENT)
    assert StackBranch.PARENT not in [branch.name for branch in stacked]


def test_a_branch_on_another_parent_is_not_stacked_on_the_named_one():
    """
    A branch on another parent is not stacked on the named one.
    """
    stacked = a_three_deep_stack().branches_stacked_on(branch_name=StackBranch.PARENT)
    assert StackBranch.OFF_THE_CHAIN not in [branch.name for branch in stacked]


def test_a_branch_with_nothing_above_it_has_nothing_stacked_on_it():
    """
    A branch with nothing above it has nothing stacked on it.
    """
    assert (
        a_three_deep_stack().branches_stacked_on(branch_name=StackBranch.GRANDCHILD)
        == []
    )


def test_a_chain_is_stacked_only_up_to_the_branch_that_has_landed():
    """
    A chain is stacked only up to the branch that has landed.
    """
    # A merged branch has nothing to take from the branch below it, and whatever sits on
    # it is no longer reached from below either: its parent has landed, so what it needs
    # is a reparent onto the upstream base, which a whole-board pass owns.
    stack = a_three_deep_stack(merged={StackBranch.CHILD})

    assert stack.branches_stacked_on(branch_name=StackBranch.PARENT) == []


# %% the restack plan for one subtree


def test_a_named_subtree_plans_only_what_is_stacked_on_it():
    """
    A named subtree plans only what is stacked on it.
    """
    plan = a_three_deep_stack().restack_plan(stacked_on=StackBranch.PARENT)
    assert plan == [
        RestackPlanEntry(
            branch=StackBranch.CHILD,
            parent=StackBranch.PARENT,
            strategy=IntegrationStrategy.MERGE,
        ),
        RestackPlanEntry(
            branch=StackBranch.GRANDCHILD,
            parent=StackBranch.CHILD,
            strategy=IntegrationStrategy.MERGE,
        ),
    ]


def test_naming_no_subtree_plans_the_whole_board():
    """
    Naming no subtree plans the whole board.
    """
    plan = a_three_deep_stack().restack_plan()
    assert [entry.branch for entry in plan] == [
        StackBranch.PARENT,
        StackBranch.CHILD,
        StackBranch.GRANDCHILD,
        StackBranch.OFF_THE_CHAIN,
    ]


def test_a_subtree_carries_each_branch_own_integration_strategy():
    """
    A subtree carries each branch own integration strategy.
    """
    stack = a_three_deep_stack(rebasing={StackBranch.CHILD})

    plan = stack.restack_plan(stacked_on=StackBranch.PARENT)

    assert [entry.strategy for entry in plan] == [
        IntegrationStrategy.REBASE,
        IntegrationStrategy.MERGE,
    ]


# %% the stack scoped to one branch


def scoped_branch_names(stack: Stack, branch_name: str) -> list[str]:
    """
    :param stack: The stack to scope.
    :param branch_name: The branch to scope it to.
    :return: The names of the branches the scoped stack keeps, parent before child.
    """
    return [
        branch.name for branch in stack.scoped_to(branch_name=branch_name).ordered()
    ]


def test_scoping_to_a_middle_branch_keeps_what_it_is_stacked_on_and_what_is_stacked_on_it():
    """
    Scoping to a middle branch keeps what it is stacked on and what is stacked on it.
    """
    assert scoped_branch_names(a_three_deep_stack(), StackBranch.CHILD) == [
        StackBranch.PARENT,
        StackBranch.CHILD,
        StackBranch.GRANDCHILD,
    ]


def test_scoping_to_a_branch_leaves_out_a_branch_on_another_chain():
    """
    Scoping to a branch leaves out a branch on another chain.
    """
    assert scoped_branch_names(a_three_deep_stack(), StackBranch.OFF_THE_CHAIN) == [
        StackBranch.OFF_THE_CHAIN
    ]


def test_a_scoped_stack_reparents_only_its_own_branches():
    """
    A scoped stack reparents only its own branches.
    """
    stack = a_three_deep_stack(merged={StackBranch.PARENT})

    reparents = stack.scoped_to(branch_name=StackBranch.GRANDCHILD).reparents()

    assert [reparent.branch for reparent in reparents] == [StackBranch.CHILD]


def test_scoping_to_a_branch_no_pull_request_names_keeps_nothing():
    """
    Scoping to a branch no pull request names keeps nothing.
    """
    assert scoped_branch_names(a_three_deep_stack(), StackBranch.OFF_BOARD_PARENT) == []


def test_scoping_to_the_upstream_base_is_refused():
    """
    Scoping to the upstream base is refused.
    """
    stack = a_three_deep_stack()

    with pytest.raises(BaseBranchScopeError):
        stack.scoped_to(branch_name=stack.configuration.upstream_base)


def test_scoping_to_no_branch_keeps_the_whole_stack():
    """
    Scoping to no branch keeps the whole stack.
    """
    stack = a_three_deep_stack()

    assert stack.scoped_to(branch_name=None) == stack
