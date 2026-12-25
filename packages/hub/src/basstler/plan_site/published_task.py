"""
Reading a published ranking back as the open work it was made from.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit

from krrood.exceptions import DataclassException

from basstler.github.repository import IssueReference
from basstler.plan.dependencies import ItemReference
from basstler.plan.structure import Item
from basstler.plan.work_classification import WorkKind
from basstler.plan_site.recommendations import Recommendations, RecommendedTask
from basstler.recommender.exceptions import RankingNamesNoSizeBucket
from basstler.recommender.priority_policy import PriorityPolicy, SizeBucket
from basstler.recommender.work_reference import WorkReference, WorkReferenceText
from basstler.recommender.work_task import IssueTask, RepositoryTask, WorkStart


@dataclass(frozen=True, kw_only=True)
class PublishedTask(RepositoryTask):
    """
    A task as a published ranking gives it.
    """

    published: RecommendedTask
    """
    The task in the ranking.
    """

    @classmethod
    def every_task_of(
        cls, *, recommendations: Recommendations
    ) -> tuple[PublishedTask, ...]:
        """
        :param recommendations: A ranking.
        :return: Its tasks to order anew, first ranked first.
        """
        return tuple(
            cls(
                repository=published.repository,
                leverage=published.leverage,
                published=published,
            )
            for published in recommendations.tasks
        )

    @property
    def starts_new_work(self) -> bool:
        return self.published.starts_new_work

    @property
    def takes_no_effort(self) -> bool:
        """
        :attr:`WorkTask.takes_no_effort`: only such a task is sized and counts no
        points.
        """
        return self.published.size_bucket is not None and self.published.points == 0

    @property
    def was_reviewed(self) -> bool:
        """
        :attr:`WorkTask.was_reviewed`, as published.
        """
        return self.published.was_reviewed

    @property
    def pull_request_url(self) -> str | None:
        """
        :attr:`WorkTask.pull_request_url`, as published.
        """
        return self.published.pull_request_url

    @property
    def focus_area_names(self) -> tuple[str, ...]:
        """
        :attr:`WorkTask.focus_area_names`, as published.
        """
        return self.published.focus_area_names

    @property
    def start(self) -> WorkStart:
        """
        :attr:`WorkTask.start`: the page showing the task and the command published.
        """
        return WorkStart(url=self.published.page_url, command=self.published.command)

    @property
    def work_reference(self) -> WorkReference:
        page = urlsplit(self.published.page_url)
        *_, last_name = page.path.rstrip("/").split("/")
        if self.published.task_source_name == IssueTask.source_name:
            return IssueReference(repository=self.repository, number=int(last_name))
        return ItemReference(
            notes_repository=self.repository,
            plan_id=last_name,
            item_identifier=page.fragment.removeprefix(Item.anchor_of(identifier="")),
        )

    @property
    def title(self) -> str:
        return self.published.title

    @property
    def kind(self) -> WorkKind | None:
        return self.published.kind

    @property
    def actionable_because(self) -> str:
        return self.published.actionable_because

    def size_bucket_in(self, *, policy: PriorityPolicy) -> SizeBucket | None:
        """
        :raises RankingNamesNoSizeBucket: If the policy lacks the bucket the ranking
            names.
        :return: The policy's bucket of that name, ``None`` when the ranking names none.
        """
        published_bucket = self.published.size_bucket
        if published_bucket is None:
            return None
        bucket = policy.size_bucket_named(bucket_name=published_bucket.name)
        if bucket is not None:
            return bucket
        raise RankingNamesNoSizeBucket(
            work_name=WorkReferenceText().write(owned=self.work_reference),
            size_bucket_name=published_bucket.name,
            declared_bucket_names=policy.size_bucket_names,
        )

    def findings_in(self, *, policy: PriorityPolicy) -> tuple[DataclassException, ...]:
        return ()
