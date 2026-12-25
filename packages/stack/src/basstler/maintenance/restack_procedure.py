"""
The restack itself: which steps a branch is put through, in which order, and where.

The order is the procedure, so it is stated here rather than discovered - a branch is
published only once its move has been checked. The steps run in a worktree of their own
so that switching branches never takes the pass's own tooling away from it.
"""

from __future__ import annotations

from dataclasses import dataclass
from basstler.git.commands import GitCommandRunner
from basstler.git.worktree import DetachedCheckout, ScratchWorktree
from basstler.github.repository_access import ForkPullRequests
from basstler.maintenance.restack_steps import (
    BranchOutcome,
    BranchUnderRestack,
    ConflictResponse,
    IntegrateParent,
    LeaveUnpublishedLocalCommits,
    PublishBranch,
    RefuseAnUnsafeMove,
    RefuseWithoutTheSharedHistory,
    ReportAParentThatIsGone,
    RestackOutcome,
    RestackStep,
    SkipBranchAlreadyCurrent,
    WithholdBranchStillConflicting,
)
from basstler.stack.commit_move import BranchAncestry, CommitMoveChecks
from basstler.stack.model import Stack


# %% the order that is the procedure


def restack_steps() -> tuple[RestackStep, ...]:
    """
    Every step a branch is put through, in the order that is the procedure.

    :return: The steps, in the order a branch is put through them.
    """
    return (
        WithholdBranchStillConflicting(),
        ReportAParentThatIsGone(),
        SkipBranchAlreadyCurrent(),
        LeaveUnpublishedLocalCommits(),
        RefuseWithoutTheSharedHistory(),
        IntegrateParent(),
        RefuseAnUnsafeMove(),
        PublishBranch(),
    )


@dataclass(kw_only=True)
class RestackConcludedNothingError(RuntimeError):
    """
    Raised when no step concluded a branch, which the last step always must.
    """

    branch: str
    """
    The branch left without an outcome.
    """

    def __str__(self) -> str:
        """:return: Which branch was left unconcluded."""
        return f"no restack step concluded '{self.branch}'"


# %% the restack itself


def restack(
    stack: Stack,
    git: GitCommandRunner,
    fork: ForkPullRequests,
    stacked_on: str | None = None,
) -> list[BranchOutcome]:
    """
    Put every branch whose parent moved through :func:`restack_steps`, bottom up, in a
    :class:`~basstler.git.worktree.ScratchWorktree` while the invoking checkout is
    detached. A branch above one whose outcome blocks the branches above is reported
    blocked by it; *stacked_on* limits the restack to that branch's subtree.

    :param stack: The derived stack, whose plan this executes.
    :param git: The runner naming the checkout to add the worktree to.
    :param fork: The fork, read for conflict state and written to when reporting.
    :param stacked_on: The branch whose subtree to restack, or ``None`` for every
        branch.
    :return: One outcome per branch in the plan, parent before child.
    """
    conflict_response = ConflictResponse.chosen_for(stacked_on=stacked_on)
    with (
        DetachedCheckout.detaching(git=git),
        ScratchWorktree.added_to(git=git) as switching,
    ):
        ancestry = BranchAncestry(configuration=stack.configuration, git=switching)
        checks = CommitMoveChecks(
            stack=stack,
            checked_out_branch="",
            is_ancestor=lambda candidate, descendant: ancestry.is_ancestor(
                candidate=candidate, descendant=descendant
            ),
        )
        by_name = {branch.name: branch for branch in stack.branches}
        blocking_ancestors: dict[str, str] = {}
        outcomes = []
        for entry in stack.restack_plan(stacked_on=stacked_on):
            restacking = BranchUnderRestack(
                branch=by_name[entry.branch],
                parent=entry.parent,
                strategy=entry.strategy,
                stack=stack,
                git=switching,
                fork=fork,
                checks=checks,
                conflict_response=conflict_response,
            )
            outcome = _restack_branch(restacking, blocking_ancestors.get(entry.parent))
            if outcome.outcome.blocks_branches_above:
                blocking_ancestors[entry.branch] = (
                    outcome.blocking_ancestor or entry.branch
                )
            outcomes.append(outcome)
        return outcomes


def _restack_branch(
    restacking: BranchUnderRestack, blocking_ancestor: str | None
) -> BranchOutcome:
    """:param restacking: The branch to restack.
    :param blocking_ancestor: The branch below it this pass left without its parent's
        tip, if any.
    :return: A blocked outcome naming that branch when there is one, otherwise the
        outcome of the first step that concluded it.
    :raises RestackConcludedNothingError: If no step did."""
    if blocking_ancestor is not None:
        return restacking.concluded(
            outcome=RestackOutcome.BLOCKED_BY_ANCESTOR,
            blocking_ancestor=blocking_ancestor,
            explanation=f"not attempted: `{blocking_ancestor}` below it was left "
            "unpublished this pass",
        )
    local_before = restacking.git.local_commit(branch=restacking.branch.name)
    for step in restack_steps():
        outcome = step.attempt(restacking=restacking)
        if outcome is None:
            continue
        published = outcome.pushed_commit
        local = restacking.git.local_commit(branch=restacking.branch.name)
        if published is None or local != local_before:
            return outcome
        move = restacking.git.move_branch(
            branch=restacking.branch.name, reference=published
        )
        if move.succeeded and local_before is None:
            restacking.git.follow_remote_branch(
                branch=restacking.branch.name,
                remote=restacking.configuration.fork_remote,
            )
        return outcome
    raise RestackConcludedNothingError(branch=restacking.branch.name)
