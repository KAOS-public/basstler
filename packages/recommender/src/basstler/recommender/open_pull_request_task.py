"""
What the owner does with an open pull request that no ranking names.
"""

from __future__ import annotations

from dataclasses import dataclass

from krrood.exceptions import DataclassException

from basstler.class_property import classproperty
from basstler.github.repository import IssueReference
from basstler.plan.work_classification import WorkKind
from basstler.recommender.observations import ObservedWork
from basstler.recommender.priority_policy import PriorityPolicy, SizeBucket
from basstler.recommender.seen_pull_request import SeenPullRequest
from basstler.recommender.work_reference import WorkReference
from basstler.recommender.work_task import TaskKind, WorkTask


@dataclass(frozen=True, kw_only=True)
class OpenPullRequestTask(WorkTask):
    """
    Moving on an open pull request that was seen.
    """

    pull_request: SeenPullRequest
    """
    The pull request.
    """

    landed_work: ObservedWork | None = None
    """
    The plan item it lands, ``None`` when no plan names it.
    """

    @classproperty
    def starts_new_work(cls) -> bool:
        return False

    @property
    def task_kind(self) -> TaskKind:
        """
        :attr:`WorkTask.task_kind`, by what the pull request needs.
        """
        return self.pull_request.needed_task_kind

    @property
    def pull_request_url(self) -> str:
        """
        :attr:`WorkTask.pull_request_url`: the pull request's own.
        """
        return self.pull_request.reference.url

    @property
    def page_urls(self) -> frozenset[str]:
        """
        Every page it may be named by, in lower case.
        """
        item_url = None if self.landed_work is None else self.landed_work.page_url
        return frozenset(
            url.lower() for url in (self.pull_request_url, item_url) if url is not None
        )

    @property
    def work_reference(self) -> WorkReference:
        if self.landed_work is not None:
            return self.landed_work.work
        return IssueReference(
            repository=self.pull_request.repository, number=self.pull_request.number
        )

    @property
    def title(self) -> str:
        given = None if self.landed_work is None else self.landed_work.title
        return (
            given
            or self.pull_request.title
            or f"Pull request {self.pull_request.number}"
        )

    @property
    def kind(self) -> WorkKind | None:
        return None

    @property
    def focus_area_names(self) -> tuple[str, ...]:
        """
        :attr:`WorkTask.focus_area_names`: the area the item's plan gives it.
        """
        if self.landed_work is None or self.landed_work.focus_area_name is None:
            return ()
        return (self.landed_work.focus_area_name,)

    @property
    def actionable_because(self) -> str:
        return f"pull request #{self.pull_request.number} is open"

    def size_bucket_in(self, *, policy: PriorityPolicy) -> SizeBucket | None:
        """
        :return: The bucket of the lines it changes, else of its plan's estimate.
        """
        if self.pull_request.changed_line_count is not None:
            return policy.size_bucket_holding(
                changed_line_count=self.pull_request.changed_line_count
            )
        if self.landed_work is None:
            return None
        return policy.size_bucket_named(bucket_name=self.landed_work.size)

    def findings_in(self, *, policy: PriorityPolicy) -> tuple[DataclassException, ...]:
        return ()
