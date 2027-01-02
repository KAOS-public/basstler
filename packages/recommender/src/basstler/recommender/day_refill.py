"""
What a reader of a ranking fills its day again from, without the policy that ranked it.
"""

from __future__ import annotations

from collections.abc import Iterable

from basstler.json_model import ValidatedJSONModel
from basstler.plan.dependencies import ItemReference
from basstler.recommender.priority_policy import (
    PriorityPolicy,
    TaskSourceSlotsOfTheDay,
    WeeklyTarget,
)
from basstler.recommender.task_source import IssueSource, RepositoryWork
from basstler.recommender.work_ranker import RankedTask
from basstler.recommender.work_task import IssueTask

# %% the rules


class DayFillingRules(ValidatedJSONModel):
    """
    The part of the owner's policy that says which tasks a day takes.
    """

    slots: tuple[TaskSourceSlotsOfTheDay, ...]
    """
    How many of the day's tasks each task source fills, in the order they are filled.
    """

    weekly_targets: tuple[WeeklyTarget, ...] | None
    """
    The least share of the week each focus area takes, ``None`` when the policy has such
    shares and the site does not publish them.
    """

    @classmethod
    def from_policy(
        cls, *, policy: PriorityPolicy, publishes_shares: bool
    ) -> DayFillingRules:
        """
        :param policy: The owner's policy.
        :param publishes_shares: Whether readers of the ranking may see the shares.
        :return: What the policy says of filling a day.
        """
        targets = policy.weekly_targets
        return cls(
            slots=policy.daily_queue.slots,
            weekly_targets=targets if publishes_shares or not targets else None,
        )


# %% the work


class StackedWork(ValidatedJSONModel):
    """
    A ranked task whose pull request is stacked on those of other ranked tasks.
    """

    work: str
    """
    The name of the task's work.
    """

    stacked_on: tuple[str, ...]
    """
    The name of each ranked work under it, which the day takes first.
    """

    @classmethod
    def every_one_among(cls, *, tasks: Iterable[RankedTask]) -> tuple[StackedWork, ...]:
        """
        :param tasks: Every task of a ranking.
        :return: Each of them stacked on another, in their order.
        """
        tasks = tuple(tasks)
        stacked = (
            cls(
                work=task.work_name,
                stacked_on=tuple(
                    base.work_name
                    for base in tasks
                    if task.is_stacked_on_any_of(tasks=(base,))
                ),
            )
            for task in tasks
        )
        return tuple(work for work in stacked if work.stacked_on)


class DayRefill(ValidatedJSONModel):
    """
    What filling the day again takes besides the ranked tasks.
    """

    rules: DayFillingRules
    """
    Which tasks a day takes.
    """

    stacked_work: tuple[StackedWork, ...]
    """
    Each ranked task the day takes only after others.
    """

    unfinished_work: tuple[str, ...]
    """
    The name of every plan item not done and every open issue the ranking was made from,
    set aside and waiting work included, and tracking issues left out.
    """

    def work_stacked_on(self, *, names: frozenset[str]) -> frozenset[str]:
        """
        :param names: The name of some ranked work.
        :return: The name of each ranked work stacked on any of it.
        """
        return frozenset(
            stacked.work
            for stacked in self.stacked_work
            if not names.isdisjoint(stacked.stacked_on)
        )

    @staticmethod
    def unfinished_work_in(*, repository_work: RepositoryWork) -> tuple[str, ...]:
        """
        :param repository_work: One repository's plans and issues.
        :return: The name of each of its items not done, then of each of its issues.
        """
        items = tuple(
            ItemReference(
                item_identifier=item.identifier,
                plan_id=resolver.plan.id,
                notes_repository=repository_work.repository,
            ).text
            for resolver in repository_work.plans
            for item in resolver.plan.items
            if not item.is_effectively_done()
        )
        issues = tuple(
            IssueTask(repository=repository_work.repository, issue=issue).work_name
            for issue in IssueSource().issues_to_take_in(work=repository_work)
        )
        return items + issues
