"""
The orders open work can be put in, interchangeable with one another.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from random import Random

from basstler.class_property import classproperty
from basstler.recommender.assessed_task import AssessedTask
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.work_ranker import WorkRanker
from basstler.recommender.work_reference import WorkReference, WorkReferenceText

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
    def arrange(self, *, tasks: Iterable[AssessedTask]) -> tuple[AssessedTask, ...]:
        """
        :param tasks: What the owner can do now.
        :return: Every one of them, the one to do first leading; equal ones keep their
            order.
        """

    def places_of(self, *, tasks: Iterable[AssessedTask]) -> dict[WorkReference, int]:
        """
        :param tasks: What the owner can do now.
        :return: Each one's place in the order, 0 for the first, in that order.
        """
        return {
            task.work_reference: place
            for place, task in enumerate(self.arrange(tasks=tasks))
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

    def arrange(self, *, tasks: Iterable[AssessedTask]) -> tuple[AssessedTask, ...]:
        ranker = WorkRanker(policy=self.policy)
        return tuple(
            sorted(
                tasks,
                key=lambda task: ranker.criteria_of(judged=task.associated_object),
            )
        )


@dataclass(frozen=True, kw_only=True)
class SmallestFirstOrder(WorkOrder):
    """
    The least effort first, work of unknown effort last.
    """

    @classproperty
    def strategy(cls) -> OrderStrategy:
        return OrderStrategy.SMALLEST_FIRST

    def arrange(self, *, tasks: Iterable[AssessedTask]) -> tuple[AssessedTask, ...]:
        return tuple(
            sorted(tasks, key=lambda task: (not task.is_effort_known, task.points))
        )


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

    def arrange(self, *, tasks: Iterable[AssessedTask]) -> tuple[AssessedTask, ...]:
        return tuple(sorted(tasks, key=lambda task: self._draw_for(task=task)))

    def _draw_for(self, *, task: AssessedTask) -> float:
        """
        :param task: A task.
        :return: Its place in the order, from 0 to 1.
        """
        work_name = WorkReferenceText().write(owned=task.work_reference)
        return Random(f"{self.seed} {work_name}").random()
