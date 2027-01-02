"""
Tests for :mod:`basstler.stack.promotability`: the one rule saying whether a branch may
be promoted to the upstream, and the link target the promotion link is built for.
"""

from __future__ import annotations

from basstler.github.pull_request_ends import PullRequestText
import pytest

from basstler.git.base_and_head import BaseAndHead
from basstler.git.branch import Branch
from basstler.stack.model import BranchStatus, PullRequest
from basstler.stack.promotability import PromotionBlocker, PromotionReadiness
from basstler.stack.promotion_link import PromotionLink, PromotionTarget

from basstler_testing.constants.stack import StackBranch
from .dataset import StackRepository, StackSampleText, build, make_configuration

# %% the blockers of one branch


def a_promotable_branch() -> PromotionReadiness:
    """
    :return: The readiness of a branch nothing holds back.
    """
    return PromotionReadiness(
        status=BranchStatus.READY,
        parent_landed=True,
        withheld=False,
        checks_failed=False,
    )


def test_a_branch_nothing_holds_back_is_promotable():
    """
    A branch nothing holds back is promotable.
    """
    readiness = a_promotable_branch()
    assert readiness.blockers == []
    assert readiness.is_promotable


@pytest.mark.parametrize(
    ("status", "blocker"),
    [
        (BranchStatus.DRAFT, PromotionBlocker.DRAFT),
        (BranchStatus.IN_REVIEW, PromotionBlocker.IN_REVIEW),
        (BranchStatus.MERGED, PromotionBlocker.MERGED),
    ],
)
def test_a_status_other_than_ready_blocks_promotion(status, blocker):
    """
    A status other than ready blocks promotion.
    """
    readiness = PromotionReadiness(
        status=status, parent_landed=True, withheld=False, checks_failed=False
    )
    assert readiness.blockers == [blocker]
    assert not readiness.is_promotable


def test_a_parent_that_has_not_landed_blocks_promotion():
    """
    A parent that has not landed blocks promotion.
    """
    readiness = PromotionReadiness(
        status=BranchStatus.READY,
        parent_landed=False,
        withheld=False,
        checks_failed=False,
    )
    assert readiness.blockers == [PromotionBlocker.PARENT_NOT_LANDED]


def test_a_withheld_branch_is_blocked():
    """
    A withheld branch is blocked.
    """
    readiness = PromotionReadiness(
        status=BranchStatus.READY,
        parent_landed=True,
        withheld=True,
        checks_failed=False,
    )
    assert readiness.blockers == [PromotionBlocker.WITHHELD]


def test_failed_checks_block_promotion():
    """
    Failed checks block promotion.
    """
    readiness = PromotionReadiness(
        status=BranchStatus.READY,
        parent_landed=True,
        withheld=False,
        checks_failed=True,
    )
    assert readiness.blockers == [PromotionBlocker.CHECKS_FAILED]


def test_a_branch_in_review_is_blocked_by_that_alone():
    """
    A branch in review is blocked by that alone.
    """
    readiness = PromotionReadiness(
        status=BranchStatus.IN_REVIEW,
        parent_landed=False,
        withheld=True,
        checks_failed=True,
    )
    assert readiness.blockers == [PromotionBlocker.IN_REVIEW]


def test_every_blocker_is_listed_in_declaration_order():
    """
    Every blocker is listed in declaration order.
    """
    readiness = PromotionReadiness(
        status=BranchStatus.DRAFT,
        parent_landed=False,
        withheld=True,
        checks_failed=True,
    )
    assert readiness.blockers == [
        PromotionBlocker.DRAFT,
        PromotionBlocker.PARENT_NOT_LANDED,
        PromotionBlocker.WITHHELD,
        PromotionBlocker.CHECKS_FAILED,
    ]


# %% the stack asks the same rule


def test_the_stack_promotes_exactly_the_branches_its_rule_finds_promotable():
    """
    The stack promotes exactly the branches its rule finds promotable.
    """
    fork = StackRepository.FORK.value.full_name
    stack = build(
        [
            PullRequest(
                number=1,
                branch_names=BaseAndHead(
                    base=StackBranch.BASE, head=StackBranch.PARENT
                ),
                draft=False,
                head_repository=fork,
            ),
            PullRequest(
                number=2,
                branch_names=BaseAndHead(
                    base=StackBranch.PARENT, head=StackBranch.CHILD
                ),
                draft=False,
                head_repository=fork,
            ),
            PullRequest(
                number=3,
                branch_names=BaseAndHead(
                    base=StackBranch.BASE, head=StackBranch.FEATURE
                ),
                draft=True,
                head_repository=fork,
            ),
        ]
    )
    assert [branch.name for branch in stack.promotion_order()] == [
        branch.name
        for branch in stack.maintained_branches()
        if stack.readiness_of(branch=branch).is_promotable
    ]
    assert [branch.name for branch in stack.promotion_order()] == [StackBranch.PARENT]


# %% the link target


def test_the_target_of_a_configuration_names_its_upstream_base_and_fork():
    """
    The target of a configuration names its upstream base and fork.
    """
    configuration = make_configuration()
    assert PromotionTarget.from_configuration(
        configuration=configuration
    ) == PromotionTarget(
        upstream_base=Branch(
            repository=configuration.upstream_repository,
            name=configuration.upstream_base,
        ),
        fork=configuration.fork_repository,
    )


def test_a_link_built_for_a_target_is_the_link_built_for_its_configuration():
    """
    A link built for a target is the link built for its configuration.
    """
    configuration = make_configuration()
    target = PromotionTarget.from_configuration(configuration=configuration)
    assert PromotionLink.from_target(
        target=target,
        branch=StackBranch.FEATURE,
        text=PullRequestText(
            title=StackSampleText.TITLE, body=StackSampleText.SHORT_BODY
        ),
    ) == PromotionLink.build(
        configuration=configuration,
        branch=StackBranch.FEATURE,
        text=PullRequestText(
            title=StackSampleText.TITLE, body=StackSampleText.SHORT_BODY
        ),
    )
