"""
The sources tasks are drawn from: each reads one repository's plans and issues and names
what the owner can do there now, and what waits on someone else.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from functools import cached_property

from basstler.class_property import classproperty
from basstler.github.account import GitHubAccount
from basstler.github.issue import AuthoredIssue
from basstler.github.repository import HasRepository
from basstler.github.repository_resources import TypeBinding
from basstler.plan.dependencies import DependencyResolver
from basstler.plan.structure import Item, Plan
from basstler.plan.tracking_issue import NewPlanTrackingIssue
from basstler.recommender.dependent_items import DependentItems
from basstler.recommender.work_task import (
    IssueTask,
    PullRequestStage,
    PullRequestStageTask,
    StartableItemTask,
    WaitingReason,
    WaitingWork,
    WorkTask,
)

# %% what a source reads


@dataclass(frozen=True, kw_only=True)
class RepositoryWork(HasRepository):
    """
    What one repository holds to work on: its plans and its open issues.
    """

    plans: tuple[DependencyResolver, ...]
    """
    Each valid plan of the repository's notes with its dependencies resolved, every item
    holding its live state, its pull request and that pull request's record.
    """

    open_issues: tuple[AuthoredIssue, ...] = ()
    """
    The repository's open issues, pull requests left out.
    """

    owner: GitHubAccount | None = None
    """
    The account the work is ranked for, ``None`` when it is unknown.
    """

    locate_item_card: Callable[[Plan, Item], str] | None = None
    """
    The address of the card of an item of :attr:`plans`, given its plan and the item,
    ``None`` when the plans have no published page.
    """

    def page_url_of(self, *, plan: Plan, item: Item) -> str:
        """
        :param plan: One of :attr:`plans`.
        :param item: An item of it.
        :return: The page showing the item: its card, or the repository without one.
        """
        if self.locate_item_card is None:
            return self.repository.url
        return self.locate_item_card(plan, item)

    @cached_property
    def dependent_items(self) -> DependentItems:
        """
        Which items of :attr:`plans` wait on which.
        """
        return DependentItems.from_plans(plans=self.plans)

    @cached_property
    def tracking_issue_numbers(self) -> frozenset[int]:
        """
        The number of each issue a plan of :attr:`plans` is tracked in.
        """
        return frozenset(
            resolver.plan.tracking_issue
            for resolver in self.plans
            if resolver.plan.tracking_issue is not None
        )


# %% the sources


@dataclass(frozen=True, kw_only=True)
class TaskSource[Task: WorkTask](TypeBinding, ABC):
    """
    Draws the tasks of one class from a repository's work.
    """

    @classproperty
    def task_source_name(cls) -> str:
        """
        The name a slot of the policy's daily queue gives this source.
        """
        return cls.bound_type_argument(generic_base=TaskSource).source_name

    @abstractmethod
    def tasks_in(self, *, work: RepositoryWork) -> list[Task]:
        """
        :param work: One repository's work.
        :return: Each task the owner can act on there now.
        """

    @abstractmethod
    def waiting_work_in(self, *, work: RepositoryWork) -> list[WaitingWork]:
        """
        :param work: One repository's work.
        :return: What this source finds there that waits on someone else or is held by a
            blocker.
        """


@dataclass(frozen=True, kw_only=True)
class StartableItemSource(TaskSource[StartableItemTask]):
    """
    The items ready to start and not set aside; waiting, those not started whose
    dependency was handed over and those only a blocker holds.
    """

    def tasks_in(self, *, work: RepositoryWork) -> list[StartableItemTask]:
        return [
            StartableItemTask(
                repository=work.repository,
                plan=resolver.plan,
                item=item,
                leverage=work.dependent_items.count_committed_items_waiting_on(
                    plan=resolver.plan, item=item
                ),
                freed_item_count=work.dependent_items.count_items_freed_by(
                    plan=resolver.plan, item=item
                ),
            )
            for resolver in work.plans
            for item in resolver.plan.items_worked_on
            if resolver.is_ready_to_start(item=item)
        ]

    def waiting_work_in(self, *, work: RepositoryWork) -> list[WaitingWork]:
        return [
            WaitingWork(
                work.repository,
                item.title,
                handover.url or work.page_url_of(plan=resolver.plan, item=item),
                WaitingReason.HANDED_OVER,
            )
            for resolver in work.plans
            for item in resolver.plan.items_worked_on
            if item.is_yet_to_start
            and (handover := resolver.handover_waited_on(item=item)) is not None
        ] + [
            WaitingWork(
                work.repository,
                item.title,
                work.page_url_of(plan=resolver.plan, item=item),
                WaitingReason.BLOCKER,
                tuple(item.blockers),
            )
            for resolver in work.plans
            for item in resolver.plan.items_worked_on
            if not item.has_open_pull_request
            and resolver.is_held_only_by_blockers(item=item)
        ]


@dataclass(frozen=True, kw_only=True)
class PullRequestStageSource(TaskSource[PullRequestStageTask]):
    """
    The open pull requests of items not set aside: a task for each at the stage it needs
    its owner at, the others waiting.
    """

    def tasks_in(self, *, work: RepositoryWork) -> list[PullRequestStageTask]:
        return [
            PullRequestStageTask(
                repository=work.repository,
                plan=resolver.plan,
                item=item,
                stage=stage,
                base_pull_request_urls=work.dependent_items.pull_request_urls_under(
                    plan=resolver.plan, item=item
                ),
                leverage=work.dependent_items.count_committed_items_waiting_on(
                    plan=resolver.plan, item=item
                ),
                freed_item_count=work.dependent_items.count_items_freed_by(
                    plan=resolver.plan, item=item
                ),
            )
            for resolver in work.plans
            for item in resolver.plan.items_worked_on
            if (stage := self.stage_due_on(item=item)) is not None
        ]

    def waiting_work_in(self, *, work: RepositoryWork) -> list[WaitingWork]:
        return [
            WaitingWork(
                work.repository,
                item.title,
                item.pull_request_reference.url,
                WaitingReason.from_item(item=item),
            )
            for resolver in work.plans
            for item in resolver.plan.items_worked_on
            if item.has_open_pull_request and self.stage_due_on(item=item) is None
        ]

    def stage_due_on(self, *, item: Item) -> type[PullRequestStage] | None:
        """
        :param item: A plan item holding its live state.
        :return: The stage the item's open pull request is at, ``None`` when it is at
            none, the item has no open pull request or is an experiment.
        """
        if not item.has_open_pull_request or item.is_experiment:
            return None
        return PullRequestStage.most_applicable(record=item.pull_request_record)


@dataclass(frozen=True, kw_only=True)
class IssueSource(TaskSource[IssueTask]):
    """
    The open issues no plan is tracked in: a task for each that nobody else is assigned
    to, the others waiting.
    """

    def tasks_in(self, *, work: RepositoryWork) -> list[IssueTask]:
        return [
            IssueTask(repository=work.repository, issue=issue)
            for issue in self.issues_to_take_in(work=work)
            if not issue.is_assigned_only_to_others(account=work.owner)
        ]

    def waiting_work_in(self, *, work: RepositoryWork) -> list[WaitingWork]:
        return [
            WaitingWork(work.repository, issue.title, issue.url, WaitingReason.ASSIGNEE)
            for issue in self.issues_to_take_in(work=work)
            if issue.is_assigned_only_to_others(account=work.owner)
        ]

    def issues_to_take_in(self, *, work: RepositoryWork) -> list[AuthoredIssue]:
        """
        :param work: One repository's work.
        :return: Its open issues, without those a plan is or was tracked in.
        """
        return [
            issue
            for issue in work.open_issues
            if issue.number not in work.tracking_issue_numbers
            and not issue.title.startswith(NewPlanTrackingIssue.title_start)
        ]
