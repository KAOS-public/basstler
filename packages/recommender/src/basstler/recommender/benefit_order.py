"""
The benefit order: a weighted sum of named features, each of which explains itself, and
the same sum with every weight equal, which it is held against.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Annotated

import pydantic
from pydantic import AfterValidator, ConfigDict, Field, FiniteFloat

from basstler.class_property import classproperty
from basstler.recommender.assessed_task import AssessedTask
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitSize,
    EvidenceBasis,
    PreferenceDirection,
    PrivateInputs,
)
from basstler.recommender.work_order import OrderStrategy, WorkOrder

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
    What it takes, 1 for the largest size bucket; unknown effort moves nothing.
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


@dataclass(frozen=True, kw_only=True)
class FeatureContribution:
    """
    How far one feature moves one task, and why.
    """

    feature: Beneficiary | WorkFeature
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

    By default every feature counts the same, for or against the work as the owner agreed,
    except the blocked days, which count nothing.
    """

    feature_weights: Annotated[
        dict[Beneficiary | WorkFeature, FiniteFloat],
        AfterValidator(
            FilledFrom(
                defaults={
                    **dict.fromkeys(Beneficiary, 1.0),
                    WorkFeature.BLOCKED_DAYS: 0.0,
                    WorkFeature.EFFORT: -1.0,
                    WorkFeature.NEAR_DEADLINE: 1.0,
                    WorkFeature.PREFERENCE: 1.0,
                    WorkFeature.STARTED: 1.0,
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
                    EvidenceBasis.REPEATED: 0.8,
                    EvidenceBasis.ONCE: 0.5,
                    EvidenceBasis.OPINION: 0.2,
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
    How many days ahead a deadline starts to count.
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

    def arrange(self, *, tasks: Iterable[AssessedTask]) -> tuple[AssessedTask, ...]:
        return tuple(
            sorted(
                tasks,
                key=lambda task: (self.score_of(task=task), task.leverage),
                reverse=True,
            )
        )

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
        :return: The features that move it, the one moving it furthest first.
        """
        contributions = (
            *self._benefit_contributions(task=task),
            *self._blocked_contributions(task=task),
            *self._effort_contributions(task=task),
            *self._deadline_contributions(task=task),
            *self._preference_contributions(task=task),
            *self._started_contributions(task=task),
        )
        return tuple(
            sorted(
                (moving for moving in contributions if moving.amount != 0),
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
                value=(
                    self.weights.benefit_values[benefit.size]
                    * self.weights.basis_trust[benefit.basis]
                ),
                weight=self.weights.feature_weights[benefit.beneficiary],
                explanation=benefit.reason,
                basis=benefit.basis,
                evidence_url=task.evidence_url_of(benefit=benefit),
            )
            for benefit in task.benefits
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
        return (
            FeatureContribution(
                feature=WorkFeature.BLOCKED_DAYS,
                value=min(
                    1, len(blocked_days) / self.weights.most_counted_blocked_days
                ),
                weight=self.weights.feature_weights[WorkFeature.BLOCKED_DAYS],
                explanation=(
                    f"What it solves blocked you on {len(blocked_days)} days, last on "
                    f"{latest_day}."
                ),
                evidence_url=latest_occurrence.evidence_url,
            ),
        )

    def _effort_contributions(
        self, *, task: AssessedTask
    ) -> tuple[FeatureContribution, ...]:
        """
        :param task: A task.
        :return: What its effort takes away, none when it is unknown.
        """
        if task.effort is None:
            return ()
        return (
            FeatureContribution(
                feature=WorkFeature.EFFORT,
                value=task.effort,
                weight=self.weights.feature_weights[WorkFeature.EFFORT],
                explanation=(
                    f"It counts {task.points} of the {task.size_buckets[-1].points} "
                    "points of the largest work."
                ),
            ),
        )

    def _deadline_contributions(
        self, *, task: AssessedTask
    ) -> tuple[FeatureContribution, ...]:
        """
        :param task: A task.
        :return: What a near deadline adds, none when it is far, passed or not set.
        """
        deadline = task.correction.deadline
        if deadline is None:
            return ()
        days_left = (deadline - self.day).days
        near_days = self.weights.near_deadline_days
        if not 0 <= days_left < near_days:
            return ()
        return (
            FeatureContribution(
                feature=WorkFeature.NEAR_DEADLINE,
                value=1 - days_left / near_days,
                weight=self.weights.feature_weights[WorkFeature.NEAR_DEADLINE],
                explanation=f"It is due on {deadline}, in {days_left} days.",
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
    What each feature counts, equal weights until the owner's file adjusts them.
    """

    @classproperty
    def strategy(cls) -> OrderStrategy:
        return OrderStrategy.BENEFIT


@dataclass(frozen=True, kw_only=True)
class EqualWeightsOrder(WeightedSumOrder):
    """
    The weighted sum by the default weights whatever the owner's file says: the order
    any adjusted weights have to beat.
    """

    @property
    def weights(self) -> BenefitWeights:
        return BenefitWeights()

    @classproperty
    def strategy(cls) -> OrderStrategy:
        return OrderStrategy.EQUAL_WEIGHTS
