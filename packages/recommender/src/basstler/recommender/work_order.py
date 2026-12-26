"""
The orders open work can be put in, interchangeable with one another.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Iterable
from dataclasses import astuple, dataclass
from enum import StrEnum
from itertools import groupby
from math import comb
from random import Random

from basstler.class_property import classproperty
from basstler.recommender.assessed_task import AssessedTask
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.work_ranker import WorkRanker
from basstler.recommender.work_reference import WorkReference, WorkReferenceText

type OrderPosition = tuple[float, ...]
"""
What an order compares tasks by, the criterion compared first leading.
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


class PlacingReason(StrEnum):
    """
    What put a task before the next one an order could have taken.
    """

    HIGHER_SUM = "what counts for it adds up to more"
    MORE_WAITING = "more other items wait on it"
    TAKES_NO_EFFORT = "it only needs merging"
    KIND = "its kind comes first in the policy"
    STARTED = "it is already started"
    REVIEWED = "it was already reviewed"
    SIZED = "it is known how large it is"
    SMALLER = "it is smaller"
    DRAWN = "it was drawn at random"
    PUBLISHED_FIRST = (
        "the order cannot tell it from the next, which the site ranks lower"
    )
    NEXT_STEP = "it is the next step of the goal with the least time to spare"
    REVIEW_BEGUN = "a review you began and never sent comes before a new one"
    BELOW_IN_STACK = "what builds on it is read after it"
    ASKED_TODAY = "it was asked about earlier on the same day"
    ONLY_CHOICE = "there was no other work to choose from"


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

    @classproperty
    @abstractmethod
    def criteria(cls) -> tuple[PlacingReason, ...]:
        """
        What each part of :meth:`position_of` says of the task it puts first.
        """

    def placing_reason_of(
        self, *, task: AssessedTask, others: Iterable[AssessedTask]
    ) -> PlacingReason:
        """
        :param task: The task the order puts first.
        :param others: The tasks it was chosen from, itself left out.
        :return: The first criterion that puts it before the best of the others.
        """
        ranked = self.arrange(tasks=others)
        if not ranked:
            return PlacingReason.ONLY_CHOICE
        return next(
            (
                criterion
                for criterion, own, next_best in zip(
                    self.criteria,
                    self.position_of(task=task),
                    self.position_of(task=ranked[0]),
                    strict=True,
                )
                if own != next_best
            ),
            PlacingReason.PUBLISHED_FIRST,
        )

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

    def count_ties(self, *, tasks: Iterable[AssessedTask]) -> int:
        """
        :param tasks: What the owner can do now.
        :return: How many pairs of them the order cannot tell apart.
        """
        group_sizes = Counter(self.places_of(tasks=tasks).values()).values()
        return sum(comb(group_size, 2) for group_size in group_sizes)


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

    @classproperty
    def criteria(cls) -> tuple[PlacingReason, ...]:
        return (
            PlacingReason.TAKES_NO_EFFORT,
            PlacingReason.KIND,
            PlacingReason.STARTED,
            PlacingReason.REVIEWED,
            PlacingReason.MORE_WAITING,
            PlacingReason.SMALLER,
        )

    def position_of(self, *, task: AssessedTask) -> OrderPosition:
        # The judged task alone, so that no private correction moves the site's order.
        return astuple(
            WorkRanker(policy=self.policy).criteria_of(judged=task.associated_object)
        )


@dataclass(frozen=True, kw_only=True)
class SmallestFirstOrder(WorkOrder):
    """
    The least effort first, work of unknown effort last.
    """

    @classproperty
    def strategy(cls) -> OrderStrategy:
        return OrderStrategy.SMALLEST_FIRST

    @classproperty
    def criteria(cls) -> tuple[PlacingReason, ...]:
        return PlacingReason.SIZED, PlacingReason.SMALLER

    def position_of(self, *, task: AssessedTask) -> OrderPosition:
        return not task.is_effort_known, task.ledger_points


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

    @classproperty
    def criteria(cls) -> tuple[PlacingReason, ...]:
        return (PlacingReason.DRAWN,)

    def position_of(self, *, task: AssessedTask) -> OrderPosition:
        work_name = WorkReferenceText().write(owned=task.work_reference)
        return (Random(f"{self.seed} {work_name}").random(),)
