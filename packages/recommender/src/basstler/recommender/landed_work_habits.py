"""
What the merged pull requests show of where the effort goes and how long reviews take.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta
from functools import cached_property

from basstler.github.repository import Repository
from basstler.recommender.effort_estimate import EffortStudy
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.spread import Spread
from basstler.recommender.wording import CountedNoun
from basstler.recommender.work_findings import (
    FindingBasis,
    FindingConfidence,
    WorkFinding,
)
from basstler.recommender.work_habit import CalendarWeek, WorkHabit
from basstler.recommender.work_past import LandedChange, WorkGroup

# %% where the effort goes


@dataclass(frozen=True, kw_only=True)
class WeekOfPoints:
    """
    What landed in one week.
    """

    points: int
    """
    The points of everything.
    """

    tool_points: int
    """
    The points of the owner's own tools.
    """

    @property
    def tool_share(self) -> float:
        """
        The part of the own tools.
        """
        return self.tool_points / self.points


@dataclass(frozen=True, kw_only=True)
class ShareOfOwnTools(WorkHabit):
    """
    Whether own tools take more of the weeks than the policy plans.
    """

    policy: PriorityPolicy
    """
    The policy with the most share and the size buckets.
    """

    recent_week_count: int = 8
    """
    How many of the last weeks are told apart.
    """

    least_points: int = 12
    """
    How many points have to land in a week for its share to mean anything.
    """

    @cached_property
    def weeks(self) -> tuple[WeekOfPoints, ...]:
        """
        Every full week with enough landed work, the first one leading.
        """
        changes_by_week: dict[CalendarWeek, list[LandedChange]] = defaultdict(list)
        for change in self.past.changes:
            changes_by_week[CalendarWeek.holding(moment=change.landed_at)].append(
                change
            )
        weeks = (
            WeekOfPoints(
                points=self._points_of(changes=changes_by_week[week]),
                tool_points=self._points_of(
                    changes=[
                        change
                        for change in changes_by_week[week]
                        if change.group is WorkGroup.TOOLS
                    ]
                ),
            )
            for week in self.full_weeks
        )
        return tuple(week for week in weeks if week.points >= self.least_points)

    def _points_of(self, *, changes: list[LandedChange]) -> int:
        """
        :param changes: Merged pull requests.
        :return: The points of the lines written by hand.
        """
        return sum(
            self.policy.size_bucket_holding(
                changed_line_count=change.hand_written_line_count
            ).points
            for change in changes
            if change.hand_written_line_count > 0
        )

    def finding(self) -> WorkFinding | None:
        target = self.policy.capped_target
        if target is None or not self.weeks:
            return None
        most_share = target.most_point_share_of_the_week
        over_count = sum(week.tool_share > most_share for week in self.weeks)
        if 2 * over_count <= len(self.weeks):
            return None
        recent = self.weeks[-self.recent_week_count :]
        recent_share = sum(week.tool_points for week in recent) / sum(
            week.points for week in recent
        )
        return WorkFinding(
            id="share-of-own-tools",
            week=self.monday,
            title=f"Your own tools take {recent_share:.0%} of the merged work",
            text=(
                f"Your plan gives your own tools at most {most_share:.0%} of a week. "
                f"In the last {len(recent)} weeks they took {recent_share:.0%} of the "
                f"points that were merged. Tools can be worth it, but it leaves "
                f"{1 - recent_share:.0%} for everything else."
            ),
            evidence=(
                f"Over {most_share:.0%} in {over_count} of {len(self.weeks)} weeks with "
                "enough merged work. Another explanation: only merged code is counted. "
                "Reading, writing papers, experiments and private repositories are not "
                "seen, and tool work is merged faster because it needs no other person."
            ),
            basis=self.basis_of(case_count=len(self.weeks)),
            confidence=FindingConfidence.MEDIUM,
            try_this=(
                "Begin the day with one piece that is not about your tools. Open the "
                "tools after it."
            ),
        )


# %% waiting for a reviewer


@dataclass(frozen=True, kw_only=True)
class WaitForOthers(WorkHabit):
    """
    After how long the wait for somebody else's merge stops being usual.
    """

    looked_back: timedelta = timedelta(days=150)
    """
    How far back merges are looked at.
    """

    @cached_property
    def waits_by_repository(self) -> dict[Repository, Spread]:
        """
        How many days each pull request somebody else merged had waited, by repository;
        the owner's own tools need nobody else.
        """
        days: dict[Repository, list[float]] = defaultdict(list)
        for change in self.past.changes:
            is_recent = change.landed_at >= self.past.looked_at - self.looked_back
            needs_others = (
                change.group is WorkGroup.RESEARCH and not change.is_merged_by_author
            )
            if is_recent and needs_others:
                days[change.repository].append(
                    change.wait_after_last_commit / timedelta(days=1)
                )
        return {
            repository: Spread(values=tuple(waits))
            for repository, waits in days.items()
        }

    def finding(self) -> WorkFinding | None:
        measured = {
            repository: waits
            for repository, waits in self.waits_by_repository.items()
            if self.basis_of(case_count=len(waits.values)) is FindingBasis.MEASURED
        }
        if not measured:
            return None
        repository, waits = max(
            measured.items(), key=lambda entry: entry[1].value_at(share=0.9)
        )
        unusual_after = max(1, math.ceil(waits.value_at(share=0.9)))
        usual_wait = CountedNoun(
            count=max(1, math.ceil(waits.middle)), singular="day"
        ).text
        return WorkFinding(
            id="wait-for-others",
            week=self.monday,
            title=f"After {unusual_after} days without a merge, ask",
            text=(
                f"In {repository.name}, half of your pull requests are merged within "
                f"{usual_wait} after your last commit, and "
                f"nine of ten within {unusual_after} days. A longer wait is not usual "
                "there, so a question is fair."
            ),
            evidence=(
                f"{len(waits.values)} pull requests that somebody else merged in the "
                f"last {self.looked_back.days} days; three of four within "
                f"{max(1, math.ceil(waits.value_at(share=0.75)))} days. Only merged ones are seen, so "
                "the ones still waiting are missing here. Another explanation for a "
                "long wait: the reviewer asked for something and it is your turn."
            ),
            basis=FindingBasis.MEASURED,
            confidence=FindingConfidence.MEDIUM,
            try_this=(
                f"Write one friendly line to the reviewer after {unusual_after} days, "
                "not earlier and not much later."
            ),
        )


# %% how big a planned piece is


@dataclass(frozen=True, kw_only=True)
class PlannedPiecesPerDay(WorkHabit):
    """
    How many planned pieces fit in a day, by what finished ones took.
    """

    policy: PriorityPolicy
    """
    The policy with the points of a day and the size buckets.
    """

    @cached_property
    def finished_points(self) -> tuple[int, ...]:
        """
        What each finished planned piece took.
        """
        study = EffortStudy(past=self.past, policy=self.policy)
        return tuple(
            self.policy.size_buckets[work.size_position].points
            for work in study.finished_work
            if work.piece is not None
        )

    @cached_property
    def named_points(self) -> tuple[int, ...]:
        """
        The points the plans name for each open piece they size.
        """
        buckets = (
            self.policy.size_bucket_named(bucket_name=piece.latest_size)
            for piece in self.past.pieces
            if piece.end is None and not piece.is_set_aside
        )
        return tuple(bucket.points for bucket in buckets if bucket is not None)

    def finding(self) -> WorkFinding | None:
        if not self.finished_points or not self.named_points:
            return None
        taken = Spread(values=self.finished_points).mean
        named = Spread(values=self.named_points).mean
        if taken <= named:
            return None
        budget = self.policy.daily_queue.maximum_point_budget_for_the_day
        fitting_count = max(1, round(budget / taken))
        return WorkFinding(
            id="planned-pieces-per-day",
            week=self.monday,
            title=f"About {fitting_count} planned pieces fill a day",
            text=(
                f"A finished planned piece took {taken:.1f} points on average. The "
                f"plans give the open ones {named:.1f}. With {budget} points a day, "
                f"that makes about {fitting_count} pieces, fewer than the plans say."
            ),
            evidence=(
                f"{len(self.finished_points)} finished and {len(self.named_points)} "
                "open pieces, but not the same ones: almost no finished piece had a "
                "size before it began. Points come from lines of code, so thinking, "
                "reading and meetings are missing. Another explanation: the open pieces "
                "may really be smaller."
            ),
            basis=FindingBasis.OBSERVED,
            confidence=FindingConfidence.LOW,
            try_this=(
                f"Plan {fitting_count} pieces for a day. Take one more only when they "
                "are done."
            ),
        )
