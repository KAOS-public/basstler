"""
The day of a published ranking filled again without some of its work.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace

from basstler.plan.work_classification import WorkKind
from basstler.plan_site.recommendations import (
    DayQueue,
    Recommendations,
    RecommendedTask,
)
from basstler.recommender.work_ranker import DayCandidate, DiverseDay, QueueOfTheDay

# %% a published task as a day's queue sees it


@dataclass(frozen=True, kw_only=True)
class PublishedCandidate(DayCandidate):
    """
    A task read back from a published ranking, which a day may take.
    """

    task: RecommendedTask
    """
    The task as published.
    """

    stacked_on: frozenset[str]
    """
    The name of each ranked work its pull request is stacked on.
    """

    @property
    def work_name(self) -> str:
        return self.task.work

    @property
    def source_name(self) -> str:
        return self.task.task_source_name

    @property
    def points(self) -> int:
        return self.task.points

    @property
    def kind(self) -> WorkKind | None:
        return self.task.kind

    @property
    def focus_area_names(self) -> tuple[str, ...]:
        return self.task.focus_areas

    def is_stacked_on_any_of(self, *, tasks: Iterable[PublishedCandidate]) -> bool:
        return not self.stacked_on.isdisjoint(task.work_name for task in tasks)

    @classmethod
    def every_one_of(
        cls, *, recommendations: Recommendations
    ) -> tuple[PublishedCandidate, ...]:
        """
        :param recommendations: A ranking holding what fills its day again.
        :return: Each of its tasks, first ranked first.
        """
        stacked_on = {
            stacked.work: frozenset(stacked.stacked_on)
            for stacked in recommendations.refill.stacked_work
        }
        return tuple(
            cls(task=task, stacked_on=stacked_on.get(task.work, frozenset()))
            for task in recommendations.tasks
        )


# %% the day


@dataclass(frozen=True, kw_only=True)
class DiverseDayWithout(DiverseDay):
    """
    The diverse day without some of the ranked work, which still comes before the work
    stacked on it.
    """

    left_out: frozenset[str]
    """
    The name of each work the day does not take.
    """

    def admits(self, *, ranked: DayCandidate) -> bool:
        """
        :meth:`DayQueueChoice.admits`: a task not left out.
        """
        return ranked.work_name not in self.left_out


@dataclass(frozen=True, kw_only=True)
class RefilledDay:
    """
    The diverse day of a published ranking, filled again without some of its work.
    """

    recommendations: Recommendations
    """
    The ranking, which publishes every rule its day is filled by.
    """

    left_out: frozenset[str]
    """
    The name of each work the day does not take.
    """

    @property
    def day_queue(self) -> DayQueue:
        """
        The day as the site would have published it.
        """
        refill = self.recommendations.refill
        queue = QueueOfTheDay[PublishedCandidate](
            choice=DiverseDayWithout(
                weekly_targets=refill.rules.weekly_targets, left_out=self.left_out
            ),
            maximum_point_budget_for_the_day=self.recommendations.maximum_point_budget_for_the_day,
        )
        candidates = PublishedCandidate.every_one_of(
            recommendations=self.recommendations
        )
        for slot in refill.rules.slots:
            queue.fill(slot=slot, ranked_tasks=candidates)
        return replace(
            self.recommendations.diverse_day,
            tasks=tuple(candidate.task for candidate in queue.tasks),
        )
