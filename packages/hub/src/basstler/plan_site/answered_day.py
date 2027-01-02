"""
The diverse day of a published ranking as its owner's answers leave it.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from functools import cached_property

from basstler.plan_site.recommendations import (
    DayQueue,
    Recommendations,
    RecommendedTask,
)
from basstler.plan_site.refilled_day import RefilledDay
from basstler.recommender.answered_day_list import (
    AnsweredDayList,
    PutOffTask,
    UnfilledDay,
)
from basstler.recommender.listed_work import ListedWork
from basstler.recommender.work_answer import AnswerLog, PutOff
from basstler.recommender.work_name import WorkName

# %% the day


@dataclass(frozen=True, kw_only=True)
class AnsweredDay:
    """
    A ranking read together with its owner's answers.
    """

    recommendations: Recommendations
    """
    The ranking.
    """

    answer_log: AnswerLog
    """
    What the owner answered; an answer about work not ranked changes nothing.
    """

    read_at: datetime
    """
    The moment the day is read, with its zone, which decides what is still put off.
    """

    @cached_property
    def put_offs(self) -> tuple[tuple[RecommendedTask, PutOff], ...]:
        """
        Each ranked task put off now, with the answer that did, first ranked first.
        """
        holding = self.answer_log.put_offs_holding(
            now=self.read_at,
            listed=ListedWork.from_ranking(
                refill=self.recommendations.refill, origin=self.recommendations.origin
            ),
        )
        work_name = WorkName()
        return tuple(
            (task, holding[work])
            for task in self.recommendations.tasks
            if (work := work_name.read(value=task.work)) in holding
        )

    @property
    def left_out(self) -> frozenset[str]:
        """
        The name of each work put off now.
        """
        return frozenset(task.work for task, _ in self.put_offs)

    @property
    def unfilled_because(self) -> UnfilledDay | None:
        """
        Why the day keeps the place of work put off empty, ``None`` when it does not.
        """
        refill = self.recommendations.refill
        if self.left_out.isdisjoint(
            task.work for task in self.recommendations.diverse_day.tasks
        ):
            return None
        if refill is None:
            return UnfilledDay.RULES_NOT_PUBLISHED
        if refill.rules.weekly_targets is None:
            return UnfilledDay.SHARES_NOT_PUBLISHED
        return None

    @property
    def day_queue(self) -> DayQueue:
        """
        The day without the work put off.
        """
        published = self.recommendations.diverse_day
        if self.left_out.isdisjoint(task.work for task in published.tasks):
            return published
        if self.unfilled_because is None:
            return RefilledDay(
                recommendations=self.recommendations, left_out=self.left_out
            ).day_queue
        refill = self.recommendations.refill
        gone = self.left_out | (
            refill.work_stacked_on(names=self.left_out) if refill else frozenset()
        )
        return replace(
            published,
            tasks=tuple(task for task in published.tasks if task.work not in gone),
        )

    @property
    def day_list(self) -> AnsweredDayList:
        """
        The day on its own, saying what was put off and until when.
        """
        remaining = replace(
            self.recommendations,
            tasks=tuple(
                task
                for task in self.recommendations.tasks
                if task.work not in self.left_out
            ),
        )
        return AnsweredDayList.from_day_list(
            day_list=remaining.day_list_of(day=self.day_queue),
            put_off=tuple(
                PutOffTask(title=task.title, repository=task.repository, answer=answer)
                for task, answer in self.put_offs
            ),
            unfilled_because=self.unfilled_because,
        )
