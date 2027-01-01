"""
The benefit order: a weighted sum of named features, each of which explains itself, and
the same sum with every weight equal, which it is held against.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum
from typing import Annotated

import pydantic
from pydantic import AfterValidator, ConfigDict, Field, FiniteFloat

from basstler.class_property import classproperty
from basstler.recommender.assessed_task import AssessedTask, UsefulWaitingWork
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitJudgement,
    BenefitSize,
    EvidenceBasis,
    PreferenceDirection,
    PrivateInputs,
)
from basstler.recommender.wording import CountedNoun, DueDay
from basstler.recommender.work_order import (
    OrderPosition,
    OrderStrategy,
    PlacingReason,
    WorkOrder,
)

# %% features


class WorkFeature(StrEnum):
    """
    What moves work in the benefit order besides whom it helps, each a value from 0 to
    1.
    """

    BLOCKED_DAYS = "blocked_days"
    """
    The days a problem it solves really blocked the owner, 1 from
    :attr:`BenefitWeights.most_counted_blocked_days` on.
    """

    EFFORT = "effort"
    """
    What it takes, 1 for the largest size bucket; work nothing sizes counts as the
    middle of the sized work, so that not knowing neither helps nor hurts.
    """

    NEAR_DEADLINE = "near_deadline"
    """
    How near its deadline is, from 0 for far or passed to 1 for today.
    """

    PREFERENCE = "preference"
    """
    Whether the owner wants more of it, -1 when they want less.
    """

    STARTED = "started"
    """
    Whether an open pull request already holds it.
    """


class InheritedFeature(StrEnum):
    """
    What work has of other work, which no weight makes more or less than that is worth.
    """

    FREED_WORK = "freed_work"
    """
    What it lacks itself to the benefit of the most useful work that waits for it.
    """


type CountedFeature = Beneficiary | WorkFeature | InheritedFeature
"""
Everything that moves work in the benefit order.
"""


@dataclass(frozen=True, kw_only=True)
class FeatureContribution:
    """
    How far one feature moves one task, and why.
    """

    feature: CountedFeature
    """
    The feature; a beneficiary stands for the benefit to it.
    """

    value: float
    """
    How much of the feature the task has.
    """

    weight: float
    """
    What one unit of the feature counts.
    """

    explanation: str
    """
    Why the task has that much of it, in one sentence.
    """

    basis: EvidenceBasis | None = None
    """
    What a benefit rests on, ``None`` for a feature that is no judgement.
    """

    evidence_url: str | None = None
    """
    Where the evidence is recorded, ``None`` when nothing records it.
    """

    @property
    def amount(self) -> float:
        """
        What the feature adds to the task's score.
        """
        return self.value * self.weight


# %% weights


@dataclass(frozen=True, kw_only=True)
class FilledFrom[Key, Value]:
    """
    A field check filling the keys a file leaves out from default values.
    """

    defaults: Mapping[Key, Value]
    """
    The value of each key.
    """

    def __call__(self, given: dict[Key, Value]) -> dict[Key, Value]:
        """
        :param given: The values the file holds.
        :return: Those, and the default of every key it leaves out.
        """
        return {**self.defaults, **given}


class BenefitWeights(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.WEIGHTS.name)
):
    """
    What each feature counts in the benefit order.

    By default whom the work helps, a near deadline and the owner's preferences decide;
    effort and being started only part otherwise near equal work, and blocked days count
    nothing.
    """

    feature_weights: Annotated[
        dict[Beneficiary | WorkFeature, FiniteFloat],
        AfterValidator(
            FilledFrom(
                defaults={
                    **dict.fromkeys(Beneficiary, 1.0),
                    WorkFeature.BLOCKED_DAYS: 0.0,
                    WorkFeature.EFFORT: -0.02,
                    WorkFeature.NEAR_DEADLINE: 1.0,
                    WorkFeature.PREFERENCE: 1.0,
                    WorkFeature.STARTED: 0.02,
                }
            )
        ),
        Field(default_factory=dict, validate_default=True),
    ]
    """
    What one unit of each feature counts.
    """

    benefit_values: Annotated[
        dict[BenefitSize, Annotated[float, Field(ge=0, le=1)]],
        AfterValidator(
            FilledFrom(
                defaults={
                    BenefitSize.LOT: 1.0,
                    BenefitSize.SOME: 0.5,
                    BenefitSize.LITTLE: 0.2,
                    BenefitSize.NONE: 0.0,
                }
            )
        ),
        Field(default_factory=dict, validate_default=True),
    ]
    """
    How much of a benefit each size is.
    """

    basis_trust: Annotated[
        dict[EvidenceBasis, Annotated[float, Field(ge=0, le=1)]],
        AfterValidator(
            FilledFrom(
                defaults={
                    EvidenceBasis.MEASURED: 1.0,
                    EvidenceBasis.REPEATED: 0.9,
                    EvidenceBasis.ONCE: 0.8,
                    EvidenceBasis.OPINION: 0.7,
                }
            )
        ),
        Field(default_factory=dict, validate_default=True),
    ]
    """
    The part of a benefit that counts, by what its judgement rests on.
    """

    most_counted_blocked_days: pydantic.PositiveInt = 5
    """
    The blocked days past which more of them count no further.
    """

    near_deadline_days: pydantic.PositiveInt = 14
    """
    How many days ahead a deadline is near.
    """


# %% the orders


@dataclass(frozen=True, kw_only=True)
class WeightedSumOrder(WorkOrder, ABC):
    """
    The highest weighted sum of features first; how many items wait on a task decides
    only between equal sums.
    """

    day: date
    """
    The day the work is ordered for.
    """

    score_decimals: int = 6
    """
    The decimal places past which two sums count as equal.
    """

    @property
    @abstractmethod
    def weights(self) -> BenefitWeights:
        """
        What each feature counts.
        """

    @classproperty
    def criteria(cls) -> tuple[PlacingReason, ...]:
        return PlacingReason.HIGHER_SUM, PlacingReason.MORE_WAITING

    def position_of(self, *, task: AssessedTask) -> OrderPosition:
        return -self.score_of(task=task), -task.leverage

    def is_due_soon(self, *, task: AssessedTask) -> bool:
        """
        :param task: A task.
        :return: Whether its deadline is near and has not passed.
        """
        deadline = task.deadline
        last_near_day = self.day + timedelta(days=self.weights.near_deadline_days)
        return deadline is not None and self.day <= deadline <= last_near_day

    def nearest_due(self, *, tasks: Iterable[AssessedTask]) -> list[AssessedTask]:
        """
        :param tasks: Some tasks.
        :return: Those of them due soon that share the nearest deadline.
        """
        due_soon = [task for task in tasks if self.is_due_soon(task=task)]
        nearest = min((task.deadline for task in due_soon), default=None)
        return [task for task in due_soon if task.deadline == nearest]

    def score_of(self, *, task: AssessedTask) -> float:
        """
        :param task: A task.
        :return: The sum of what its features add; an unknown benefit adds nothing and
            is named in :attr:`AssessedTask.sizes_by_beneficiary`.
        """
        return round(
            sum(contribution.amount for contribution in self.explain(task=task)),
            self.score_decimals,
        )

    def explain(self, *, task: AssessedTask) -> tuple[FeatureContribution, ...]:
        """
        :param task: A task.
        :return: The features that move it, the one moving it furthest first, then the
            judgements that it does not help someone.
        """
        contributions = (
            *self._benefit_contributions(task=task),
            *self._freed_work_contributions(task=task),
            *self._blocked_contributions(task=task),
            *self._effort_contributions(task=task),
            *self._deadline_contributions(task=task),
            *self._preference_contributions(task=task),
            *self._started_contributions(task=task),
        )
        return tuple(
            sorted(
                (
                    contribution
                    for contribution in contributions
                    if contribution.amount != 0 or contribution.basis is not None
                ),
                key=lambda contribution: abs(contribution.amount),
                reverse=True,
            )
        )

    def _benefit_contributions(
        self, *, task: AssessedTask
    ) -> tuple[FeatureContribution, ...]:
        """
        :param task: A task.
        :return: What each benefit judged so far adds, discounted by its basis.
        """
        return tuple(
            FeatureContribution(
                feature=benefit.beneficiary,
                value=self._trusted_value_of(benefit=benefit),
                weight=self.weights.feature_weights[benefit.beneficiary],
                explanation=benefit.reason,
                basis=benefit.basis,
                evidence_url=task.evidence_url_of(benefit=benefit),
            )
            for benefit in task.benefits
        )

    def _trusted_value_of(self, *, benefit: BenefitJudgement) -> float:
        """
        :param benefit: A benefit.
        :return: How much of it there is, discounted by its basis.
        """
        return (
            self.weights.benefit_values[benefit.size]
            * self.weights.basis_trust[benefit.basis]
        )

    def _benefit_sum_of(self, *, benefits: Iterable[BenefitJudgement]) -> float:
        """
        :param benefits: Whom one piece of work helps.
        :return: What that counts together.
        """
        return sum(
            self._trusted_value_of(benefit=benefit)
            * self.weights.feature_weights[benefit.beneficiary]
            for benefit in benefits
        )

    def most_useful_freed_by(self, *, task: AssessedTask) -> UsefulWaitingWork | None:
        """
        :param task: A task.
        :return: Of the work it frees the piece that helps most, ``None`` when it frees
            none.
        """
        return max(
            task.work_freed,
            key=lambda freed: self._benefit_sum_of(benefits=freed.benefits),
            default=None,
        )

    def _freed_work_contributions(
        self, *, task: AssessedTask
    ) -> tuple[FeatureContribution, ...]:
        """
        :param task: A task.
        :return: What it lacks to count as much as the most useful work it frees, none
            when it lacks nothing.
        """
        most_useful = self.most_useful_freed_by(task=task)
        if most_useful is None:
            return ()
        lacking = self._benefit_sum_of(
            benefits=most_useful.benefits
        ) - self._benefit_sum_of(benefits=task.benefits)
        if lacking <= 0:
            return ()
        return (
            FeatureContribution(
                feature=InheritedFeature.FREED_WORK,
                value=lacking,
                weight=1,
                explanation=f"\u201c{most_useful.title}\u201d waits for it.",
            ),
        )

    def _blocked_contributions(
        self, *, task: AssessedTask
    ) -> tuple[FeatureContribution, ...]:
        """
        :param task: A task.
        :return: What the days its problems blocked the owner add, none without any.
        """
        blocked_days = task.blocked_days
        if not blocked_days:
            return ()
        latest_day, latest_occurrence = next(iter(blocked_days.items()))
        blocked_time = CountedNoun(count=len(blocked_days), singular="day").text
        return (
            FeatureContribution(
                feature=WorkFeature.BLOCKED_DAYS,
                value=min(
                    1, len(blocked_days) / self.weights.most_counted_blocked_days
                ),
                weight=self.weights.feature_weights[WorkFeature.BLOCKED_DAYS],
                explanation=(
                    f"What it solves blocked you on {blocked_time}, last on {latest_day}."
                ),
                evidence_url=latest_occurrence.evidence_url,
            ),
        )

    def _effort_contributions(
        self, *, task: AssessedTask
    ) -> tuple[FeatureContribution, ...]:
        """
        :param task: A task.
        :return: What its effort takes away.
        """
        largest_points = task.size_buckets[-1].points
        explanation = (
            f"It counts {task.ledger_points} of the {largest_points} points of the "
            "largest work."
        )
        if not task.is_effort_known:
            explanation = (
                "Nobody said how large it is, so its size moves it neither before nor "
                "behind the middle of the sized work."
            )
        return (
            FeatureContribution(
                feature=WorkFeature.EFFORT,
                value=task.effort,
                weight=self.weights.feature_weights[WorkFeature.EFFORT],
                explanation=explanation,
            ),
        )

    def _deadline_contributions(
        self, *, task: AssessedTask
    ) -> tuple[FeatureContribution, ...]:
        """
        :param task: A task.
        :return: What a near deadline adds, none when it is far, passed or not set.
        """
        if not self.is_due_soon(task=task):
            return ()
        due = DueDay(deadline=task.deadline, day=self.day).text
        days_left = (task.deadline - self.day).days
        return (
            FeatureContribution(
                feature=WorkFeature.NEAR_DEADLINE,
                value=1 - days_left / self.weights.near_deadline_days,
                weight=self.weights.feature_weights[WorkFeature.NEAR_DEADLINE],
                explanation=(
                    f"“{task.freed_work.title}” waits for it and {due}."
                    if task.frees_dated_work_first
                    else f"It {due}."
                ),
            ),
        )

    def _preference_contributions(
        self, *, task: AssessedTask
    ) -> tuple[FeatureContribution, ...]:
        """
        :param task: A task.
        :return: What the preferences matching it add or take away together, nothing
            when as many want more of it as less.
        """
        directions = Counter(
            preference.direction for preference in task.matching_preferences
        )
        surplus = (
            directions[PreferenceDirection.MORE] - directions[PreferenceDirection.LESS]
        )
        if surplus == 0:
            return ()
        wanted = PreferenceDirection.MORE if surplus > 0 else PreferenceDirection.LESS
        texts = " ".join(
            preference.text
            for preference in task.matching_preferences
            if preference.direction is wanted
        )
        return (
            FeatureContribution(
                feature=WorkFeature.PREFERENCE,
                value=1 if wanted is PreferenceDirection.MORE else -1,
                weight=self.weights.feature_weights[WorkFeature.PREFERENCE],
                explanation=f"You want {wanted.value} of it: {texts}",
            ),
        )

    def _started_contributions(
        self, *, task: AssessedTask
    ) -> tuple[FeatureContribution, ...]:
        """
        :param task: A task.
        :return: What being started already adds, none for new work.
        """
        if task.starts_new_work:
            return ()
        return (
            FeatureContribution(
                feature=WorkFeature.STARTED,
                value=1,
                weight=self.weights.feature_weights[WorkFeature.STARTED],
                explanation="It is already started.",
            ),
        )


@dataclass(frozen=True, kw_only=True)
class BenefitOrder(WeightedSumOrder):
    """
    The weighted sum by the owner's own weights.
    """

    weights: BenefitWeights = BenefitWeights()
    """
    What each feature counts, the default weights until the owner's file adjusts them.
    """

    @classproperty
    def strategy(cls) -> OrderStrategy:
        return OrderStrategy.BENEFIT


@dataclass(frozen=True, kw_only=True)
class EqualWeightsOrder(WeightedSumOrder):
    """
    The weighted sum in which every feature counts the same, for or against the work,
    and blocked days nothing: the baseline any other weights have to beat, whatever the
    owner's file or the defaults say.
    """

    @property
    def weights(self) -> BenefitWeights:
        return BenefitWeights(
            feature_weights={
                **dict.fromkeys((*Beneficiary, *WorkFeature), 1.0),
                WorkFeature.EFFORT: -1.0,
                WorkFeature.BLOCKED_DAYS: 0.0,
            },
            benefit_values={
                BenefitSize.LOT: 1.0,
                BenefitSize.SOME: 0.5,
                BenefitSize.LITTLE: 0.2,
                BenefitSize.NONE: 0.0,
            },
            basis_trust={
                EvidenceBasis.MEASURED: 1.0,
                EvidenceBasis.REPEATED: 0.8,
                EvidenceBasis.ONCE: 0.5,
                EvidenceBasis.OPINION: 0.2,
            },
            most_counted_blocked_days=5,
            near_deadline_days=14,
        )

    @classproperty
    def strategy(cls) -> OrderStrategy:
        return OrderStrategy.EQUAL_WEIGHTS
