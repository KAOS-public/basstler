"""
What finished work says of the effort of open work, and how far to trust it: every rule
is first tried on work that is finished already.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from typing import Annotated

from pydantic import AfterValidator, AwareDatetime, ConfigDict

from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.priority_policy import (
    NamedPolicyEntry,
    PolicySection,
    PriorityPolicy,
    SizeBucket,
)
from basstler.recommender.private_inputs import HasWorkReference, PrivateInputs
from basstler.recommender.spread import Spread
from basstler.recommender.wording import CountedNoun
from basstler.recommender.work_past import (
    LandedChange,
    PlannedPiece,
    WorkGroup,
    WorkPast,
)

# %% the file


class EffortBasis(StrEnum):
    """
    What an estimate of effort rests on.
    """

    PLAN = "plan"
    SIMILAR_WORK = "similar_work"


class PointRange(PolicySection):
    """
    How many points some finished pieces usually took: the fewest sizes next to each
    other that hold more than half of them, and of those the ones that hold the most.
    """

    points_low: int
    """
    The points of the smallest of those sizes.
    """

    points: int
    """
    What at least half of them did not exceed.
    """

    points_high: int
    """
    The points of the largest of those sizes.
    """

    @property
    def text(self) -> str:
        """
        Such as ``usually 4 to 8 points``.
        """
        highest = CountedNoun(count=self.points_high, singular="point").text
        if self.points_low == self.points_high:
            return f"usually {highest}"
        return f"usually {self.points_low} to {highest}"


class WorkEffort(NamedPolicyEntry, HasWorkReference, PointRange):
    """
    An estimate of the effort of one open piece of work, which is no fact.
    """

    basis: EffortBasis
    """
    What it rests on.
    """

    similar_count: int
    """
    How many finished pieces it was made from.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.work_name


class UsualEffort(PointRange):
    """
    What a finished piece of a plan usually took, whatever it was.
    """

    finished_count: int
    """
    How many finished pieces there are.
    """

    mean_points: float
    """
    What they took on average.
    """


class SizeRuleComparison(PolicySection):
    """
    How well one rule guessed the size of finished work it was not told.
    """

    rule_name: str
    """
    The rule in plain words.
    """

    case_count: int
    """
    How many finished pieces it was tried on.
    """

    exact_count: int
    """
    How many of them it guessed right.
    """

    within_one_size_count: int
    """
    How many of them it missed by one size at most.
    """

    mean_sizes_off: float
    """
    How many sizes it was off on average.
    """


class PlanSizeRecord(HasWorkReference):
    """
    How far the size a plan named was from what the work took.
    """

    planned_points: int
    """
    The points of the size the plan named before the work began.
    """

    taken_points: int
    """
    The points of the lines written by hand.
    """

    commit_days: int
    """
    The number of days its commits were written on.
    """


class EffortEstimates(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.EFFORT.name)
):
    """
    The estimates, and what shows how far to trust them.
    """

    made_at: AwareDatetime | None = None
    """
    When they were made, ``None`` before the first time.
    """

    works: Annotated[
        tuple[WorkEffort, ...], AfterValidator(NamedPolicyEntry.refuse_repeated_names)
    ] = ()
    """
    The estimates; none when similar work guessed no better than one answer for all.
    """

    usual_effort: UsualEffort | None = None
    """
    What a finished piece of a plan usually took, ``None`` while too few are finished.
    """

    rule_comparisons: tuple[SizeRuleComparison, ...] = ()
    """
    How well each rule guessed finished work.
    """

    plan_sizes: tuple[PlanSizeRecord, ...] = ()
    """
    Every finished piece whose plan named a size before it began.
    """


# %% finished work


@dataclass(frozen=True, kw_only=True)
class FinishedWork:
    """
    A merged pull request with the piece of a plan it finished, if any.
    """

    change: LandedChange
    """
    The pull request.
    """

    piece: PlannedPiece | None
    """
    The piece, ``None`` for work no plan held.
    """

    size_position: int
    """
    The place of its size bucket among the policy's, the smallest one 0.
    """

    @property
    def plan_id(self) -> str | None:
        """
        The plan of the piece, ``None`` for work no plan held.
        """
        return None if self.piece is None else self.piece.reference.plan_id


# %% the rules


class SizeRule(ABC):
    """
    A way to guess the size of a piece of work before it is done.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """
        The rule in plain words.
        """

    @abstractmethod
    def size_position(
        self,
        *,
        work: FinishedWork,
        earlier: tuple[FinishedWork, ...],
        policy: PriorityPolicy,
    ) -> int | None:
        """
        :param work: The work to guess, whose own size is not to be looked at.
        :param earlier: The work that had landed when it began.
        :param policy: The policy with the size buckets.
        :return: The place of the bucket it guesses, ``None`` when the rule says nothing
            of the work.
        """


@dataclass(frozen=True, kw_only=True)
class AlwaysBucket(SizeRule):
    """
    Says the same size of all work.
    """

    bucket_name: str
    """
    The size.
    """

    @property
    def name(self) -> str:
        return f"always {self.bucket_name}"

    def size_position(
        self,
        *,
        work: FinishedWork,
        earlier: tuple[FinishedWork, ...],
        policy: PriorityPolicy,
    ) -> int | None:
        return policy.size_bucket_names.index(self.bucket_name)


@dataclass(frozen=True, kw_only=True)
class PlansOwnSize(SizeRule):
    """
    Believes the plan.
    """

    @property
    def name(self) -> str:
        return "the size in the plan"

    def size_position(
        self,
        *,
        work: FinishedWork,
        earlier: tuple[FinishedWork, ...],
        policy: PriorityPolicy,
    ) -> int | None:
        planned_size = None if work.piece is None else work.piece.planned_size
        if planned_size not in policy.size_bucket_names:
            return None
        return policy.size_bucket_names.index(planned_size)


@dataclass(frozen=True, kw_only=True)
class SimilarWork(SizeRule):
    """
    Says the middle size of the finished work of the same plan, or of the same group
    while the plan has too little.
    """

    least_same_plan_count: int = 3
    """
    How many finished pieces of the same plan are enough.
    """

    @property
    def name(self) -> str:
        return "the middle of similar finished work"

    def similar_among(
        self,
        *,
        finished: tuple[FinishedWork, ...],
        plan_id: str | None,
        group: WorkGroup,
    ) -> tuple[FinishedWork, ...]:
        """
        :param finished: Finished work.
        :param plan_id: The plan of the work to guess, ``None`` without one.
        :param group: What the work to guess is for.
        :return: The finished work most like it.
        """
        same_plan = tuple(
            work for work in finished if plan_id is not None and work.plan_id == plan_id
        )
        if len(same_plan) >= self.least_same_plan_count:
            return same_plan
        return tuple(work for work in finished if work.change.group is group)

    def size_position(
        self,
        *,
        work: FinishedWork,
        earlier: tuple[FinishedWork, ...],
        policy: PriorityPolicy,
    ) -> int | None:
        similar = self.similar_among(
            finished=earlier, plan_id=work.plan_id, group=work.change.group
        )
        if not similar:
            return None
        return int(
            Spread(values=tuple(known.size_position for known in similar)).middle
        )


# %% the study


@dataclass(frozen=True, kw_only=True)
class EffortStudy:
    """
    What the past says of effort.
    """

    past: WorkPast
    """
    The past.
    """

    policy: PriorityPolicy
    """
    The policy with the size buckets.
    """

    least_earlier_count: int = 3
    """
    How much work of its group has to have landed before a piece for it to be a case.
    """

    least_usual_count: int = 20
    """
    How many finished pieces of plans it takes to say what is usual.
    """

    least_gain: float = 0.1
    """
    How many sizes closer similar work has to guess on average to be worth telling, one
    size for one piece in ten.
    """

    @cached_property
    def finished_work(self) -> tuple[FinishedWork, ...]:
        """
        Every merged pull request with lines written by hand.
        """
        piece_by_change = {
            piece.change.identity: piece
            for piece in self.past.pieces
            if piece.change is not None
        }
        return tuple(
            FinishedWork(
                change=change,
                piece=piece_by_change.get(change.identity),
                size_position=self._bucket_position_of(change=change),
            )
            for change in self.past.changes
            if change.hand_written_line_count > 0
        )

    def _bucket_position_of(self, *, change: LandedChange) -> int:
        """
        :param change: A merged pull request.
        :return: The place of its size bucket.
        """
        bucket = self.policy.size_bucket_holding(
            changed_line_count=change.hand_written_line_count
        )
        return self.policy.size_buckets.index(bucket)

    # %% the test on the past

    @cached_property
    def _cases(self) -> tuple[tuple[FinishedWork, tuple[FinishedWork, ...]], ...]:
        """
        Each finished piece with the work that had landed when it began, where that is
        enough to guess from.
        """
        cases = (
            (
                work,
                tuple(
                    other
                    for other in self.finished_work
                    if other.change.landed_at < work.change.began_at
                ),
            )
            for work in self.finished_work
        )
        return tuple(
            (work, earlier)
            for work, earlier in cases
            if sum(known.change.group is work.change.group for known in earlier)
            >= self.least_earlier_count
        )

    def comparison_of(self, *, rule: SizeRule) -> SizeRuleComparison:
        """
        :param rule: A rule.
        :return: How well it guessed the finished work it says anything of.
        """
        sizes_off = [
            abs(guessed - work.size_position)
            for work, earlier in self._cases
            if (
                guessed := rule.size_position(
                    work=work, earlier=earlier, policy=self.policy
                )
            )
            is not None
        ]
        return SizeRuleComparison(
            rule_name=rule.name,
            case_count=len(sizes_off),
            exact_count=sizes_off.count(0),
            within_one_size_count=sizes_off.count(0) + sizes_off.count(1),
            mean_sizes_off=sum(sizes_off) / len(sizes_off) if sizes_off else 0,
        )

    @cached_property
    def _constant_comparisons(self) -> tuple[SizeRuleComparison, ...]:
        """
        How well one answer for all work guessed, for each answer.
        """
        return tuple(
            self.comparison_of(rule=AlwaysBucket(bucket_name=name))
            for name in self.policy.size_bucket_names
        )

    @cached_property
    def comparisons(self) -> tuple[SizeRuleComparison, ...]:
        """
        How well each rule guessed, those without a single case left out.
        """
        compared = (
            self.comparison_of(rule=PlansOwnSize()),
            self.comparison_of(rule=SimilarWork()),
            *self._constant_comparisons,
        )
        return tuple(comparison for comparison in compared if comparison.case_count)

    @property
    def similar_work_is_better(self) -> bool:
        """
        Whether similar work guesses closer than every one answer for all, by at least
        :attr:`least_gain`.
        """
        similar = self.comparison_of(rule=SimilarWork())
        return similar.case_count > 0 and all(
            similar.mean_sizes_off <= constant.mean_sizes_off - self.least_gain
            for constant in self._constant_comparisons
        )

    # %% the open work

    @property
    def unsized_pieces(self) -> tuple[PlannedPiece, ...]:
        """
        The open pieces whose plan names no size.
        """
        return tuple(
            piece
            for piece in self.past.pieces
            if piece.end is None
            and not piece.is_set_aside
            and piece.latest_size is None
        )

    def _estimated_works(self) -> Iterator[WorkEffort]:
        """
        :return: What similar work says of each open piece without a size.
        """
        rule = SimilarWork()
        for piece in self.unsized_pieces:
            similar = rule.similar_among(
                finished=self.finished_work,
                plan_id=piece.reference.plan_id,
                group=piece.group,
            )
            if similar:
                low, middle, high = self._points_of(works=similar)
                yield WorkEffort(
                    work=piece.reference,
                    points_low=low,
                    points=middle,
                    points_high=high,
                    basis=EffortBasis.SIMILAR_WORK,
                    similar_count=len(similar),
                )

    def _points_of(self, *, works: tuple[FinishedWork, ...]) -> tuple[int, int, int]:
        """
        :param works: Finished work, at least one piece.
        :return: The numbers of a :class:`PointRange`, the lowest first.
        """
        positions = [work.size_position for work in works]
        buckets = self.policy.size_buckets
        runs = (
            range(first, first + length)
            for length in range(1, len(buckets) + 1)
            for first in range(len(buckets) - length + 1)
        )
        run = max(
            (
                run
                for run in runs
                if 2 * sum(position in run for position in positions) > len(positions)
            ),
            key=lambda run: (
                -len(run),
                sum(position in run for position in positions),
            ),
        )
        middle = int(Spread(values=tuple(positions)).middle)
        return tuple(buckets[place].points for place in (run[0], middle, run[-1]))

    def _bucket_of(self, *, work: FinishedWork) -> SizeBucket:
        """
        :param work: Finished work.
        :return: Its size bucket.
        """
        return self.policy.size_buckets[work.size_position]

    def _usual_effort(self) -> UsualEffort | None:
        """
        :return: What the finished pieces of plans usually took, ``None`` while there
            are fewer than :attr:`least_usual_count`.
        """
        works = tuple(work for work in self.finished_work if work.piece is not None)
        if len(works) < self.least_usual_count:
            return None
        low, middle, high = self._points_of(works=works)
        points = tuple(self._bucket_of(work=work).points for work in works)
        return UsualEffort(
            finished_count=len(works),
            points_low=low,
            points=middle,
            points_high=high,
            mean_points=round(Spread(values=points).mean, 1),
        )

    def _plan_size_records(self) -> Iterator[PlanSizeRecord]:
        """
        :return: Each finished piece whose plan named a size, with what it took.
        """
        for work in self.finished_work:
            planned = self.policy.size_bucket_named(
                bucket_name=None if work.piece is None else work.piece.planned_size
            )
            if planned is not None:
                yield PlanSizeRecord(
                    work=work.piece.reference,
                    planned_points=planned.points,
                    taken_points=self._bucket_of(work=work).points,
                    commit_days=work.change.commit_day_count,
                )

    def estimates(self) -> EffortEstimates:
        """
        :return: The estimates and what shows how far to trust them.
        """
        return EffortEstimates(
            made_at=self.past.looked_at,
            works=(
                tuple(self._estimated_works()) if self.similar_work_is_better else ()
            ),
            usual_effort=self._usual_effort(),
            rule_comparisons=self.comparisons,
            plan_sizes=tuple(self._plan_size_records()),
        )
