"""
Holding orders of the same work against each other and against the owner: the pairs two
orders disagree on, the questions drawn from them, and what the answers show.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum, StrEnum
from functools import cached_property
from itertools import combinations
from math import comb
from pathlib import Path
from random import Random
from typing import Annotated

from pydantic import ConfigDict

from basstler.github.repository import IssueReference
from basstler.plan.dependencies import ItemReference
from basstler.recommender.assessed_task import AssessedTask
from basstler.recommender.exceptions import QuestionsAlreadyDrawn
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.priority_policy import PolicySection
from basstler.recommender.private_inputs import (
    PrivateInputs,
    WorkComparison,
    WorkPair,
)
from basstler.recommender.work_order import OrderStrategy, WorkOrder
from basstler.recommender.work_reference import WorkReference, WorkReferenceText
from basstler.text_file import TextFile

# %% questions


class PairOrigin(StrEnum):
    """
    Why the owner is asked about a pair.
    """

    DISAGREEMENT = "disagreement"
    """
    Two orders disagree on it, so an answer tells which of them is right.
    """

    RANDOM = "random"
    """
    It was drawn from every other pair, so its answers tell how often an order is right
    where no disagreement was looked for.
    """


class PairQuestion(PolicySection):
    """
    Two pieces of work the owner is asked to choose between.

    .. warning:: What the orders say must stay hidden from the owner until they answered.
    """

    left: Annotated[ItemReference | IssueReference, WorkReferenceText()]
    """
    The work shown on the left.
    """

    right: Annotated[ItemReference | IssueReference, WorkReferenceText()]
    """
    The work shown on the right.
    """

    origin: PairOrigin
    """
    Why the pair is asked about.
    """

    left_first_by: tuple[OrderStrategy, ...]
    """
    The strategies whose orders put the left one first.
    """

    right_first_by: tuple[OrderStrategy, ...]
    """
    The strategies whose orders put the right one first.
    """

    @property
    def pair(self) -> WorkPair:
        """
        The two pieces of work.
        """
        return frozenset((self.left, self.right))

    def strategies_agreeing_with(
        self, *, comparison: WorkComparison
    ) -> tuple[OrderStrategy, ...]:
        """
        :param comparison: The owner's answer.
        :return: The strategies that put the work the owner prefers first.
        """
        if comparison.preferred == self.left:
            return self.left_first_by
        return self.right_first_by


class PairQuestions(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.QUESTIONS.name)
):
    """
    The questions drawn so far.
    """

    questions: tuple[PairQuestion, ...] = ()
    """
    Each question, in the order to ask them.
    """

    @property
    def disagreement_pairs(self) -> frozenset[WorkPair]:
        """
        Each pair asked about because two orders disagree on it.
        """
        return frozenset(
            question.pair
            for question in self.questions
            if question.origin is PairOrigin.DISAGREEMENT
        )

    def write_to(self, *, folder: Path) -> None:
        """
        :param folder: The private folder to keep the questions in.
        :raises QuestionsAlreadyDrawn: If it already holds some.
        """
        file = folder / self.file_name
        if file.exists():
            raise QuestionsAlreadyDrawn(file=file)
        TextFile(path=file).write(text=f"{json.dumps(self.to_json(), indent=2)}\n")


# %% two orders


@dataclass(frozen=True, kw_only=True)
class OrderPairing:
    """
    Two orders of the same work.
    """

    first_order: WorkOrder
    """
    One of the orders.
    """

    second_order: WorkOrder
    """
    The other.
    """

    tasks: tuple[AssessedTask, ...]
    """
    The work both are given.
    """

    @cached_property
    def first_places(self) -> dict[WorkReference, int]:
        """
        Each piece of work's place in :attr:`first_order`, 0 for the first.
        """
        return self.first_order.places_of(tasks=self.tasks)

    @cached_property
    def second_places(self) -> dict[WorkReference, int]:
        """
        Each piece of work's place in :attr:`second_order`, 0 for the first.
        """
        return self.second_order.places_of(tasks=self.tasks)

    @property
    def pairs(self) -> tuple[tuple[WorkReference, WorkReference], ...]:
        """
        Every pair of work, the one :attr:`first_order` does not put later leading.
        """
        return tuple(combinations(self.first_places, 2))

    @property
    def disagreements(self) -> tuple[tuple[WorkReference, WorkReference], ...]:
        """
        The :attr:`pairs` the two orders put opposite ways round; one an order cannot
        tell apart is none.
        """
        return tuple(pair for pair in self.pairs if self.disagree_on(pair=pair))

    def disagree_on(self, *, pair: tuple[WorkReference, WorkReference]) -> bool:
        """
        :param pair: One of :attr:`pairs`.
        :return: Whether the two orders put it opposite ways round.
        """
        first, second = pair
        return (
            self.first_places[first] < self.first_places[second]
            and self.second_places[first] > self.second_places[second]
        )

    def strategies_putting_first(
        self, *, work: WorkReference, other: WorkReference
    ) -> tuple[OrderStrategy, ...]:
        """
        :param work: A piece of the work.
        :param other: Another.
        :return: The strategies of the orders that put *work* before *other*.
        """
        return tuple(
            order.strategy
            for order, places in (
                (self.first_order, self.first_places),
                (self.second_order, self.second_places),
            )
            if places[work] < places[other]
        )

    def draw_questions(
        self, *, disagreement_count: int, random_count: int, seed: int
    ) -> tuple[PairQuestion, ...]:
        """
        :param disagreement_count: How many pairs to draw that the orders disagree on.
        :param random_count: How many to draw from every pair left.
        :param seed: What the draw is made from; the same seed draws the same.
        :return: The questions in random order, or as many as there are pairs for. In
            half of each kind the first order's choice is on the left.
        """
        random = Random(seed)
        disagreements = self.disagreements
        drawn = random.sample(
            disagreements, k=min(disagreement_count, len(disagreements))
        )
        already_drawn = set(drawn)
        left_over = [pair for pair in self.pairs if pair not in already_drawn]
        drawn_at_random = random.sample(left_over, k=min(random_count, len(left_over)))
        questions = [
            self._question_about(
                pair=pair, origin=origin, first_choice_is_left=position % 2 == 0
            )
            for origin, pairs in (
                (PairOrigin.DISAGREEMENT, drawn),
                (PairOrigin.RANDOM, drawn_at_random),
            )
            for position, pair in enumerate(pairs)
        ]
        random.shuffle(questions)
        return tuple(questions)

    def _question_about(
        self,
        *,
        pair: tuple[WorkReference, WorkReference],
        origin: PairOrigin,
        first_choice_is_left: bool,
    ) -> PairQuestion:
        """
        :param pair: One of :attr:`pairs`.
        :param origin: Why it is asked about.
        :param first_choice_is_left: Whether the first order's choice is on the left.
        :return: The question.
        """
        left, right = pair if first_choice_is_left else reversed(pair)
        return PairQuestion(
            left=left,
            right=right,
            origin=origin,
            left_first_by=self.strategies_putting_first(work=left, other=right),
            right_first_by=self.strategies_putting_first(work=right, other=left),
        )


# %% what the answers show


@dataclass(frozen=True, kw_only=True)
class SignTest:
    """
    How often the owner sided with each of two orders on the pairs they disagree on.
    """

    first_strategy: OrderStrategy
    """
    One order's strategy.
    """

    second_strategy: OrderStrategy
    """
    The other's.
    """

    first_win_count: int
    """
    How many answers side with the first.
    """

    second_win_count: int
    """
    How many side with the second.
    """

    @classmethod
    def from_answers(
        cls,
        *,
        first_strategy: OrderStrategy,
        second_strategy: OrderStrategy,
        questions: Iterable[PairQuestion],
        comparisons: Iterable[WorkComparison],
    ) -> SignTest:
        """
        :param first_strategy: One order's strategy.
        :param second_strategy: The other's.
        :param questions: The questions asked; only those these two disagree on count.
        :param comparisons: The owner's comparisons; the last answer to a question
            counts.
        :return: How often the owner sided with each.
        """
        answers = {comparison.pair: comparison for comparison in comparisons}
        wins = Counter(
            strategy
            for question in questions
            if question.origin is PairOrigin.DISAGREEMENT
            and {*question.left_first_by, *question.right_first_by}
            == {first_strategy, second_strategy}
            and question.pair in answers
            for strategy in question.strategies_agreeing_with(
                comparison=answers[question.pair]
            )
        )
        return cls(
            first_strategy=first_strategy,
            second_strategy=second_strategy,
            first_win_count=wins[first_strategy],
            second_win_count=wins[second_strategy],
        )

    @property
    def answer_count(self) -> int:
        """
        How many answers side with either.
        """
        return self.first_win_count + self.second_win_count

    @property
    def p_value(self) -> float:
        """
        The chance of answers at least this one-sided, either way, if the owner sided
        with either order equally often; 1 without answers.
        """
        fewer_wins = min(self.first_win_count, self.second_win_count)
        one_sided = sum(comb(self.answer_count, wins) for wins in range(fewer_wins + 1))
        return min(1.0, 2 * one_sided / 2**self.answer_count)


class ComparisonOutcome(Enum):
    """
    How an order stands to one of the owner's comparisons.
    """

    AGREED = "agreed"
    """
    It puts the work the owner prefers first.
    """

    DISAGREED = "disagreed"
    """
    It puts the other work first.
    """

    UNDECIDED = "undecided"
    """
    It cannot tell the two apart.
    """

    NOT_COMPARED = "not compared"
    """
    It was not given both.
    """


@dataclass(frozen=True, kw_only=True)
class OrderAgreement:
    """
    How often one order agrees with the owner's comparisons.
    """

    strategy: OrderStrategy
    """
    The order's strategy.
    """

    agreed_count: int
    """
    How many comparisons it agrees with.
    """

    disagreed_count: int
    """
    How many it contradicts.
    """

    undecided_count: int
    """
    How many are about work it cannot tell apart.
    """

    not_compared_count: int
    """
    How many are about work it was not given.
    """


@dataclass(frozen=True, kw_only=True)
class OrderScorer:
    """
    Holds orders of the same tasks against the owner's comparisons.

    .. note:: Comparisons drawn because two orders disagree say nothing about how often an
        order is right at all.
    """

    tasks: tuple[AssessedTask, ...]
    """
    The tasks every order is given.
    """

    comparisons: tuple[WorkComparison, ...]
    """
    The owner's comparisons.
    """

    def score(self, *, order: WorkOrder) -> OrderAgreement:
        """
        :param order: An order.
        :return: How often it agrees with the owner.
        """
        places = order.places_of(tasks=self.tasks)
        outcomes = Counter(
            self._outcome_of(comparison=comparison, places=places)
            for comparison in self.comparisons
        )
        return OrderAgreement(
            strategy=order.strategy,
            agreed_count=outcomes[ComparisonOutcome.AGREED],
            disagreed_count=outcomes[ComparisonOutcome.DISAGREED],
            undecided_count=outcomes[ComparisonOutcome.UNDECIDED],
            not_compared_count=outcomes[ComparisonOutcome.NOT_COMPARED],
        )

    @staticmethod
    def _outcome_of(
        *, comparison: WorkComparison, places: dict[WorkReference, int]
    ) -> ComparisonOutcome:
        """
        :param comparison: One of the owner's comparisons.
        :param places: The place an order gives each piece of work.
        :return: How the order stands to it.
        """
        if comparison.preferred not in places or comparison.other not in places:
            return ComparisonOutcome.NOT_COMPARED
        if places[comparison.preferred] == places[comparison.other]:
            return ComparisonOutcome.UNDECIDED
        if places[comparison.preferred] < places[comparison.other]:
            return ComparisonOutcome.AGREED
        return ComparisonOutcome.DISAGREED
