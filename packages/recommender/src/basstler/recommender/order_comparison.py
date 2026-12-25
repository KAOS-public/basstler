"""
Holding orders of the same work against each other and against the owner: the pairs two
orders disagree on, the questions drawn from them, and what the answers show.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from enum import Enum, StrEnum
from functools import cached_property
from itertools import combinations, count, islice
from math import comb
from pathlib import Path
from random import Random
from typing import Annotated

from pydantic import AfterValidator, ConfigDict

from basstler.github.repository import IssueReference
from basstler.plan.dependencies import ItemReference
from basstler.recommender.assessed_task import AssessedTask
from basstler.recommender.exceptions import QuestionsAlreadyDrawn
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.priority_policy import NamedPolicyEntry, PolicySection
from basstler.recommender.private_inputs import (
    HasWorkPair,
    HasWorkReference,
    PrivateInputs,
    WorkComparison,
    WorkComparisons,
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
    It was drawn from every pair, so its answers tell how often an order is right at
    all.
    """


class ShownWork(HasWorkReference):
    """
    One side of a question.
    """

    title: str
    """
    The work's title.
    """


class PairQuestion(PolicySection):
    """
    Two pieces of work the owner is asked to choose between, and nothing that tells what
    an order says of them.
    """

    left: ShownWork
    """
    The work shown on the left.
    """

    right: ShownWork
    """
    The work shown on the right.
    """


class PairQuestions(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.QUESTIONS.name)
):
    """
    The questions drawn so far, as the owner reads them.
    """

    questions: tuple[PairQuestion, ...] = ()
    """
    Each question, in the order to ask them.
    """


class DrawnPair(NamedPolicyEntry, HasWorkPair):
    """
    What a question must not tell: why its pair was drawn and what the orders say.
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
        return frozenset((self.left, self.right))

    @property
    def distinguishing_name(self) -> str:
        return " and ".join(sorted(self.pair_name))


class QuestionKey(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.QUESTION_KEY.name)
):
    """
    The key to the questions drawn so far.

    .. warning:: It must stay hidden from the owner until they answered.
    """

    drawn_pairs: Annotated[
        tuple[DrawnPair, ...], AfterValidator(NamedPolicyEntry.refuse_repeated_names)
    ] = ()
    """
    Each question's pair, in the order they are asked about; an answer counts once.
    """

    @property
    def strategies(self) -> frozenset[OrderStrategy]:
        """
        The strategies the pairs were drawn to compare, whose word on every pair the key
        keeps.
        """
        return frozenset(
            strategy
            for drawn in self.drawn_pairs
            for strategy in (*drawn.left_first_by, *drawn.right_first_by)
        )

    def questions_about(self, *, tasks: Iterable[AssessedTask]) -> PairQuestions:
        """
        :param tasks: The tasks the pairs were drawn from.
        :return: The questions this is the key to.
        """
        title_by_work = {task.work_reference: task.title for task in tasks}
        return PairQuestions(
            questions=tuple(
                PairQuestion(
                    *(
                        ShownWork(work=work, title=title_by_work[work])
                        for work in (drawn.left, drawn.right)
                    )
                )
                for drawn in self.drawn_pairs
            )
        )

    def write_with_questions(
        self, *, tasks: Iterable[AssessedTask], folder: Path
    ) -> None:
        """
        Write the questions and, into another file, their key.

        :param tasks: The tasks the pairs were drawn from.
        :param folder: The private folder to keep both in.
        :raises QuestionsAlreadyDrawn: If it already holds either.
        """
        inputs_by_file = {
            folder / inputs.file_name: inputs
            for inputs in (self.questions_about(tasks=tasks), self)
        }
        for file in inputs_by_file:
            if file.exists():
                raise QuestionsAlreadyDrawn(file=file)
        for file, inputs in inputs_by_file.items():
            text = json.dumps(inputs.to_json(), indent=2, ensure_ascii=False)
            TextFile(path=file).write(text=f"{text}\n")


# %% two orders

type ArrangedPair = tuple[WorkReference, WorkReference]
"""
Two pieces of work, the one the first of two orders does not put later leading.
"""


@dataclass(kw_only=True)
class PairDraw:
    """
    The pairs drawn so far, in which no piece of work comes too often.
    """

    most_pairs_per_work: int
    """
    The most pairs of the draw one piece of work may stand in.
    """

    pair_count_by_work: Counter[WorkReference] = field(default_factory=Counter)
    """
    How many drawn pairs each piece of work stands in.
    """

    drawn_pairs: set[ArrangedPair] = field(default_factory=set)
    """
    Every pair drawn.
    """

    def draw_from(
        self, *, shuffled_pairs: Iterable[ArrangedPair]
    ) -> Iterator[ArrangedPair]:
        """
        :param shuffled_pairs: The pairs to draw from, in random order.
        :return: Each that was not drawn and whose work both has room left, drawn when
            it is taken.
        """
        for pair in shuffled_pairs:
            if pair in self.drawn_pairs or any(
                self.pair_count_by_work[work] == self.most_pairs_per_work
                for work in pair
            ):
                continue
            self.drawn_pairs.add(pair)
            self.pair_count_by_work.update(pair)
            yield pair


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
    def pairs(self) -> tuple[ArrangedPair, ...]:
        """
        Every pair of work, arranged by :attr:`first_order`.
        """
        return tuple(combinations(self.first_places, 2))

    @property
    def disagreements(self) -> tuple[ArrangedPair, ...]:
        """
        The :attr:`pairs` the two orders put opposite ways round; one an order cannot
        tell apart is none.
        """
        return tuple(pair for pair in self.pairs if self.disagree_on(pair))

    def disagree_on(self, pair: ArrangedPair) -> bool:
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
        self,
        *,
        disagreement_count: int,
        random_count: int,
        seed: int,
        most_pairs_per_work: int = 2,
    ) -> QuestionKey:
        """
        :param disagreement_count: How many pairs to draw that the orders disagree on.
        :param random_count: How many to draw before those, from every pair.
        :param seed: What the draw is made from; the same seed draws the same.
        :param most_pairs_per_work: The most pairs one piece of work may stand in.
        :return: The key to the questions in random order, or to as many as there are
            pairs for. In half of each kind the first order's choice is on the left.
        """
        random = Random(seed)
        shuffled_pairs = random.sample(self.pairs, k=len(self.pairs))
        draw = PairDraw(most_pairs_per_work=most_pairs_per_work)
        drawn_at_random = tuple(
            islice(draw.draw_from(shuffled_pairs=shuffled_pairs), random_count)
        )
        disagreements = tuple(
            islice(
                draw.draw_from(shuffled_pairs=filter(self.disagree_on, shuffled_pairs)),
                disagreement_count,
            )
        )
        drawn_pairs = [
            self._drawn_pair_of(
                pair=pair, origin=origin, first_choice_is_left=position % 2 == 0
            )
            for origin, pairs in (
                (PairOrigin.RANDOM, drawn_at_random),
                (PairOrigin.DISAGREEMENT, disagreements),
            )
            for position, pair in enumerate(pairs)
        ]
        random.shuffle(drawn_pairs)
        return QuestionKey(drawn_pairs=tuple(drawn_pairs))

    def _drawn_pair_of(
        self,
        *,
        pair: ArrangedPair,
        origin: PairOrigin,
        first_choice_is_left: bool,
    ) -> DrawnPair:
        """
        :param pair: One of :attr:`pairs`.
        :param origin: Why it is asked about.
        :param first_choice_is_left: Whether the first order's choice is on the left.
        :return: The pair as the key holds it.
        """
        left, right = pair if first_choice_is_left else reversed(pair)
        return DrawnPair(
            left=left,
            right=right,
            origin=origin,
            left_first_by=self.strategies_putting_first(work=left, other=right),
            right_first_by=self.strategies_putting_first(work=right, other=left),
        )


# %% what the answers show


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
class AnsweredPair:
    """
    A drawn pair with the owner's answer.
    """

    drawn: DrawnPair
    """
    The pair, as the key holds it.
    """

    comparison: WorkComparison
    """
    The answer, its work as the key names it.
    """

    @classmethod
    def match_answers(
        cls, *, drawn_pairs: Iterable[DrawnPair], comparisons: WorkComparisons
    ) -> tuple[AnsweredPair, ...]:
        """
        :param drawn_pairs: The pairs asked about.
        :param comparisons: The owner's comparisons, of which the last of a pair counts.
        :return: Those answered.
        """
        answers = (
            (drawn, comparisons.last_by_pair_name.get(drawn.pair_name))
            for drawn in drawn_pairs
        )
        return tuple(
            cls(drawn=drawn, comparison=cls._name_as_drawn(drawn=drawn, given=given))
            for drawn, given in answers
            if given is not None
        )

    @staticmethod
    def _name_as_drawn(*, drawn: DrawnPair, given: WorkComparison) -> WorkComparison:
        """
        :param drawn: A pair.
        :param given: The owner's comparison of it.
        :return: The comparison, its work as *drawn* names it.
        """
        work_reference_text = WorkReferenceText()
        left_name, preferred_name = (
            work_reference_text.caseless_name_of(reference=work)
            for work in (drawn.left, given.preferred)
        )
        if left_name == preferred_name:
            return WorkComparison(preferred=drawn.left, other=drawn.right)
        return WorkComparison(preferred=drawn.right, other=drawn.left)

    def outcome_of(self, *, strategy: OrderStrategy) -> ComparisonOutcome:
        """
        :param strategy: One of the :attr:`~QuestionKey.strategies` of the key.
        :return: How its order stood to the answer when the pair was drawn.
        """
        first_by, other_first_by = (
            (self.drawn.left_first_by, self.drawn.right_first_by)
            if self.comparison.preferred == self.drawn.left
            else (self.drawn.right_first_by, self.drawn.left_first_by)
        )
        if strategy in first_by:
            return ComparisonOutcome.AGREED
        if strategy in other_first_by:
            return ComparisonOutcome.DISAGREED
        return ComparisonOutcome.UNDECIDED


@dataclass(frozen=True, kw_only=True)
class SignTest:
    """
    How often the owner sided with each of two orders.
    """

    first_win_count: int
    """
    How many answers side with the first.
    """

    second_win_count: int
    """
    How many side with the second.
    """

    @property
    def answer_count(self) -> int:
        """
        How many answers there are.
        """
        return self.first_win_count + self.second_win_count

    @property
    def p_value(self) -> float:
        """
        The chance of answers at least this one-sided, either way, if each sided with
        either order equally often whatever the others say; 1 without answers.
        """
        fewer_wins = min(self.first_win_count, self.second_win_count)
        one_sided = sum(comb(self.answer_count, wins) for wins in range(fewer_wins + 1))
        return min(1.0, 2 * one_sided / 2**self.answer_count)


@dataclass(frozen=True, kw_only=True)
class ContestedPair:
    """
    A pair two orders disagree on, with the owner's answer.
    """

    first_choice: WorkReference
    """
    The work the first order puts first.
    """

    second_choice: WorkReference
    """
    The work the second puts first.
    """

    preferred: WorkReference
    """
    The one of the two the owner would do first.
    """


@dataclass(frozen=True, kw_only=True)
class OrderContest:
    """
    The owner's answers about the pairs two orders disagree on.
    """

    first_strategy: OrderStrategy
    """
    One order's strategy.
    """

    second_strategy: OrderStrategy
    """
    The other's.
    """

    contested_pairs: tuple[ContestedPair, ...]
    """
    Each answered pair.
    """

    @classmethod
    def from_answers(
        cls,
        *,
        first_strategy: OrderStrategy,
        second_strategy: OrderStrategy,
        drawn_pairs: Iterable[DrawnPair],
        comparisons: WorkComparisons,
    ) -> OrderContest:
        """
        :param first_strategy: One order's strategy.
        :param second_strategy: The other's.
        :param drawn_pairs: The pairs asked about; only those drawn because these two
            disagree on them count.
        :param comparisons: The owner's comparisons.
        :return: The answers about those pairs.
        """
        strategies = {(first_strategy,), (second_strategy,)}
        return cls(
            first_strategy=first_strategy,
            second_strategy=second_strategy,
            contested_pairs=tuple(
                ContestedPair(
                    first_choice=(
                        answered.drawn.left
                        if first_strategy in answered.drawn.left_first_by
                        else answered.drawn.right
                    ),
                    second_choice=(
                        answered.drawn.right
                        if first_strategy in answered.drawn.left_first_by
                        else answered.drawn.left
                    ),
                    preferred=answered.comparison.preferred,
                )
                for answered in AnsweredPair.match_answers(
                    drawn_pairs=drawn_pairs, comparisons=comparisons
                )
                if answered.drawn.origin is PairOrigin.DISAGREEMENT
                and {answered.drawn.left_first_by, answered.drawn.right_first_by}
                == strategies
            ),
        )

    @property
    def sign_test(self) -> SignTest:
        """
        How often the owner sided with each.
        """
        first_win_count = sum(
            pair.preferred == pair.first_choice for pair in self.contested_pairs
        )
        return SignTest(
            first_win_count=first_win_count,
            second_win_count=len(self.contested_pairs) - first_win_count,
        )

    def estimate_chance_of_random_orders(
        self, *, order_count: int = 10_000, seed: int = 0
    ) -> float:
        """
        Pairs sharing a piece of work are answered from one order of it, so their
        answers hang together, which a random order of all the work reproduces.

        :param order_count: How many random orders of the work to try.
        :param seed: What they are drawn from.
        :return: The share siding with either order at least as clearly as the owner.
        """
        random = Random(seed)
        numbered_choices = self._numbered_choices()
        work_count = len({work for choices in numbered_choices for work in choices})
        pair_count = len(numbered_choices)
        owner_lead = abs(2 * self.sign_test.first_win_count - pair_count)
        as_clear_count = 0
        for _ in range(order_count):
            places = random.sample(range(work_count), k=work_count)
            first_win_count = sum(
                places[first] < places[second] for first, second in numbered_choices
            )
            as_clear_count += abs(2 * first_win_count - pair_count) >= owner_lead
        # The owner's own order counts as one more, so that no chance is ever zero.
        return (as_clear_count + 1) / (order_count + 1)

    def _numbered_choices(self) -> list[tuple[int, int]]:
        """
        :return: The first and the second order's choice of each pair, every piece of
            work as a number of its own, counted from 0.
        """
        numbers = defaultdict(count().__next__)
        return [
            (numbers[pair.first_choice], numbers[pair.second_choice])
            for pair in self.contested_pairs
        ]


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

    @classmethod
    def from_outcomes(
        cls, *, strategy: OrderStrategy, outcomes: Iterable[ComparisonOutcome]
    ) -> OrderAgreement:
        """
        :param strategy: The order's strategy.
        :param outcomes: How it stands to each of the comparisons.
        :return: How often it stands which way.
        """
        outcome_counts = Counter(outcomes)
        return cls(
            strategy=strategy,
            agreed_count=outcome_counts[ComparisonOutcome.AGREED],
            disagreed_count=outcome_counts[ComparisonOutcome.DISAGREED],
            undecided_count=outcome_counts[ComparisonOutcome.UNDECIDED],
            not_compared_count=outcome_counts[ComparisonOutcome.NOT_COMPARED],
        )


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
        return OrderAgreement.from_outcomes(
            strategy=order.strategy,
            outcomes=(
                self._outcome_of(comparison=comparison, places=places)
                for comparison in self.comparisons
            ),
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


@dataclass(frozen=True, kw_only=True)
class AnsweredQuestions:
    """
    The questions drawn, held against every comparison the owner gave.
    """

    key: QuestionKey
    """
    The key to the questions.
    """

    comparisons: WorkComparisons
    """
    The owner's comparisons.
    """

    @cached_property
    def answered_pairs(self) -> tuple[AnsweredPair, ...]:
        """
        Each answered question.
        """
        return AnsweredPair.match_answers(
            drawn_pairs=self.key.drawn_pairs, comparisons=self.comparisons
        )

    @cached_property
    def answers_to_no_question(self) -> tuple[WorkComparison, ...]:
        """
        The comparisons about a pair that was never drawn.
        """
        drawn_names = {drawn.pair_name for drawn in self.key.drawn_pairs}
        return tuple(
            comparison
            for comparison in self.comparisons.comparisons
            if comparison.pair_name not in drawn_names
        )

    def count_lines(self) -> Iterator[str]:
        """
        :return: How many questions of each origin are answered, then what became of
            every comparison given.
        """
        drawn_counts, answered_counts = (
            Counter(drawn.origin for drawn in drawn_pairs)
            for drawn_pairs in (
                self.key.drawn_pairs,
                (answered.drawn for answered in self.answered_pairs),
            )
        )
        for origin in PairOrigin:
            yield (
                f"{origin}: {drawn_counts[origin]} drawn, {answered_counts[origin]} "
                f"answered, {drawn_counts[origin] - answered_counts[origin]} unanswered"
            )
        given_count = len(self.comparisons.comparisons)
        unasked_count = len(self.answers_to_no_question)
        replaced_count = given_count - unasked_count - len(self.answered_pairs)
        yield (
            f"{given_count} answers given: {len(self.answered_pairs)} counted, "
            f"{replaced_count} replaced by a later one, {unasked_count} to no question "
            "drawn"
        )

    def score(
        self, *, order: WorkOrder, tasks: tuple[AssessedTask, ...]
    ) -> OrderAgreement:
        """
        :param order: An order.
        :param tasks: The work it can still be given.
        :return: How often it agrees with the answers to the random pairs: by the key
            when they were drawn for it, else by where it puts *tasks*.
        """
        answered_pairs = [
            answered
            for answered in self.answered_pairs
            if answered.drawn.origin is PairOrigin.RANDOM
        ]
        if order.strategy in self.key.strategies:
            return OrderAgreement.from_outcomes(
                strategy=order.strategy,
                outcomes=(
                    answered.outcome_of(strategy=order.strategy)
                    for answered in answered_pairs
                ),
            )
        return OrderScorer(
            tasks=tasks,
            comparisons=tuple(answered.comparison for answered in answered_pairs),
        ).score(order=order)
