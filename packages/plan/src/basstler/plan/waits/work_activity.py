"""
Whether anybody is working on a planned item, read from its pull request and its branch.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from basstler.github.pull_request_state import (
    LivePullRequests,
    LiveState,
    PullRequestRecord,
)
from basstler.github.repository import Repository
from basstler.github.stack_configuration import (
    CommittedStackConfiguration,
    StackSetting,
)
from basstler.github.states import CombinedCheckState
from basstler.plan.dependencies import Dependency, ItemDependency, PlanDependency
from basstler.plan.model import HandoverRecord, ItemStatus
from basstler.plan.waits.ends import WaitEndKind

# %% what was read


@dataclass(frozen=True, kw_only=True)
class WorkActivity:
    """
    What GitHub and git say of the work on the planned items at one moment.
    """

    live_pull_requests: LivePullRequests
    """
    The state of the items' pull requests.
    """

    last_commit_times: Mapping[str, datetime]
    """
    When each branch that exists got its last commit, by the branch's name.
    """

    read_at: datetime
    """
    The moment both were read.
    """

    followed_repository: Repository | None = None
    """
    The one repository whose items are followed, ``None`` to follow every one.
    """

    quiet_after: timedelta = timedelta(days=7)
    """
    How long after its last commit a branch counts as no longer worked on.
    """

    needs_resolution_label: str = field(
        default_factory=lambda: CommittedStackConfiguration().values()[
            StackSetting.NEEDS_RESOLUTION_LABEL
        ]
    )
    """
    The label marking a pull request that conflicts with its base.
    """

    def is_followed(self, *, dependency: ItemDependency) -> bool:
        """
        :param dependency: A planned item.
        :return: Whether its repository is one whose items are followed.
        """
        return self.followed_repository in (None, dependency.repository)

    def has_recent_commit(self, *, branch_name: str | None) -> bool:
        """
        :param branch_name: The branch of an item, ``None`` when it names none.
        :return: Whether the branch exists and got a commit within :attr:`quiet_after`.
        """
        last_commit_time = self.last_commit_times.get(branch_name)
        return (
            last_commit_time is not None
            and self.read_at - last_commit_time <= self.quiet_after
        )

    def record_of(self, *, dependency: ItemDependency) -> PullRequestRecord:
        """
        :param dependency: An item whose pull request GitHub has.
        :return: What was read of that pull request.
        """
        return self.live_pull_requests.pull_requests_by_repository[
            dependency.repository.full_name
        ][str(dependency.item.pull_request_number)]

    def conflicts(self, *, dependency: Dependency) -> bool:
        """
        :param dependency: Something waited on.
        :return: Whether it is an item whose open pull request conflicts with its base.
        """
        return (
            isinstance(dependency, ItemDependency)
            and dependency.item.has_open_pull_request
            and self.record_of(dependency=dependency).conflicts_with_base(
                needs_resolution_label=self.needs_resolution_label
            )
        )

    # %% the state of a dependency

    def kind_of(self, *, dependency: Dependency) -> WaitEndKind:
        """
        :param dependency: Something waited on that has not landed.
        :return: The kind of end a wait on it is once nothing else holds it; a plan's
            items hold it for as long as one is open.
        """
        if dependency.is_deferred:
            return WaitEndKind.DEFERRED
        if isinstance(dependency, PlanDependency) and dependency.plan.items:
            return WaitEndKind.NOT_STARTED
        if not isinstance(dependency, ItemDependency):
            return (
                WaitEndKind.ELSEWHERE
                if dependency.live_state is LiveState.REPOSITORY_UNREADABLE
                else WaitEndKind.MISSING
            )
        if not self.is_followed(dependency=dependency):
            return WaitEndKind.ELSEWHERE
        if dependency.item.blockers or isinstance(dependency.set_aside, HandoverRecord):
            return WaitEndKind.AWAITING_ANSWER
        match dependency.live_state:
            case LiveState.CLOSED_UNMERGED | LiveState.NOT_FOUND:
                return WaitEndKind.MISSING
            case LiveState.REPOSITORY_UNREADABLE:
                return WaitEndKind.ELSEWHERE
            case LiveState.OPEN_READY:
                return WaitEndKind.AWAITING_REVIEW
            case LiveState.OPEN_DRAFT:
                return self.kind_of_draft(dependency=dependency)
        return self.kind_without_pull_request(dependency=dependency)

    def kind_of_draft(self, *, dependency: ItemDependency) -> WaitEndKind:
        """
        :param dependency: An item with an open draft pull request, which stays a draft
            until its author has reviewed it.
        :return: Whether it is being built, stalled, or left for that review.
        """
        is_recent = self.has_recent_commit(branch_name=dependency.item.branch)
        checks = self.record_of(dependency=dependency).check_state
        if is_recent and checks is not CombinedCheckState.SUCCESS:
            return WaitEndKind.BEING_BUILT
        checks_fail = checks is not None and checks.failed
        if not is_recent and (checks_fail or self.conflicts(dependency=dependency)):
            return WaitEndKind.STALLED
        return WaitEndKind.AWAITING_REVIEW

    def kind_without_pull_request(self, *, dependency: ItemDependency) -> WaitEndKind:
        """
        :param dependency: An item without a pull request.
        :return: Whether it was never started, is being built, stalled, or left on a
            branch that is gone.
        """
        item = dependency.item
        if item.status is ItemStatus.NOT_STARTED:
            return WaitEndKind.NOT_STARTED
        if self.has_recent_commit(branch_name=item.branch):
            return WaitEndKind.BEING_BUILT
        if item.branch is not None and item.branch not in self.last_commit_times:
            return WaitEndKind.MISSING
        return WaitEndKind.STALLED
