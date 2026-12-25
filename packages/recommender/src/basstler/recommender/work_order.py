"""
The orders open work can be put in, interchangeable with one another.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from itertools import groupby
from random import Random

from basstler.class_property import classproperty
from basstler.recommender.assessed_task import AssessedTask
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.work_ranker import RankingCriteria, WorkRanker
from basstler.recommender.work_reference import WorkReference, WorkReferenceText

type OrderPosition = RankingCriteria | tuple[float, int] | float
"""
What an order compares tasks by, of one type for each order.
"""

# %% the orders


class OrderStrategy(StrEnum):
    """
    The ways of ordering work a day's list can be made from.
    """

    BENEFIT = "benefit"
    EQUAL_WEIGHTS = "equal-weights"
    TODAY = "today"
    SMALLEST_FIRST = "smallest-first"
    RANDOM = "random"


class WorkOrder(ABC):
    """
    One way of ordering work.
    """

    @classproperty
    @abstractmethod
    def strategy(cls) -> OrderStrategy:
        """
        The strategy the order follows.
        """

    @abstractmethod
    def position_of(self, *, task: AssessedTask) -> OrderPosition:
        """
        :param task: Something the owner can do.
        :return: What the order compares it by: the smaller goes first, and nothing it
            knows tells equal ones apart.
        """

    def arrange(self, *, tasks: Iterable[AssessedTask]) -> tuple[AssessedTask, ...]:
        """
        :param tasks: What the owner can do now.
        :return: Every one of them, the one to do first leading; equal ones keep their
            order.
        """
        return tuple(sorted(tasks, key=lambda task: self.position_of(task=task)))

    def places_of(self, *, tasks: Iterable[AssessedTask]) -> dict[WorkReference, int]:
        """
        :param tasks: What the owner can do now.
        :return: Each one's place in the order, 0 for the first, in that order; those
            the order cannot tell apart share one.
        """
        groups = groupby(
            self.arrange(tasks=tasks), key=lambda task: self.position_of(task=task)
        )
        return {
            task.work_reference: place
            for place, (_, equal_tasks) in enumerate(groups)
            for task in equal_tasks
        }


@dataclass(frozen=True, kw_only=True)
class TodayOrder(WorkOrder):
    """
    The order the plan site publishes, as :class:`WorkRanker` ranks.
    """

    policy: PriorityPolicy
    """
    The policy the site ranks by.
    """

    @classproperty
    def strategy(cls) -> OrderStrategy:
        return OrderStrategy.TODAY

    def position_of(self, *, task: AssessedTask) -> RankingCriteria:
        return WorkRanker(policy=self.policy).criteria_of(judged=task.associated_object)


@dataclass(frozen=True, kw_only=True)
class SmallestFirstOrder(WorkOrder):
    """
    The least effort first, work of unknown effort last.
    """

    @classproperty
    def strategy(cls) -> OrderStrategy:
        return OrderStrategy.SMALLEST_FIRST

    def position_of(self, *, task: AssessedTask) -> tuple[bool, int]:
        return not task.is_effort_known, task.points


@dataclass(frozen=True, kw_only=True)
class RandomOrder(WorkOrder):
    """
    A random order, in which two tasks stand the same way round whatever others are
    ordered with them.
    """

    seed: int
    """
    What the order is drawn from; the same seed gives the same order.
    """

    @classproperty
    def strategy(cls) -> OrderStrategy:
        return OrderStrategy.RANDOM

    def position_of(self, *, task: AssessedTask) -> float:
        work_name = WorkReferenceText().write(owned=task.work_reference)
        return Random(f"{self.seed} {work_name}").random()
