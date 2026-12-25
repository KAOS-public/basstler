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
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.spread import Spread
from basstler.recommender.wording import CountedNoun, RoughWait
from basstler.recommender.work_findings import (
    FindingBasis,
    FindingConfidence,
    WorkFinding,
)
from basstler.recommender.work_habit import CalendarWeek, WorkHabit
from basstler.recommender.work_past import LandedChange, WorkGroup

# %% where the effort goes


@dataclass(frozen=True, kw_only=True)
class ShareOfOwnTools(WorkHabit):
    """
    Whether own tools took more of the last weeks than the policy allows now.
    """

    policy: PriorityPolicy
    """
    The policy with the most share and the size buckets.
    """

    recent_week_count: int = 8
    """
    How many full weeks are looked at, the last ones.
    """

    @cached_property
    def _recent_changes(self) -> tuple[LandedChange, ...]:
        """
        What was merged in them with lines written by hand.
        """
        recent_weeks = self.full_weeks[-self.recent_week_count :]
        return tuple(
            change
            for change in self.past.changes
            if CalendarWeek.holding(moment=change.landed_at) in recent_weeks
            and change.hand_written_line_count > 0
        )

    @property
    def change_count(self) -> int:
        """
        How many pull requests were merged in them.
        """
        return len(self._recent_changes)

    @property
    def tool_share(self) -> float:
        """
        The part of the own tools in their points, 0 without any.
        """
        points = {group: 0 for group in WorkGroup}
        for change in self._recent_changes:
            bucket = self.policy.size_bucket_holding(
                changed_line_count=change.hand_written_line_count
            )
            points[change.group] += bucket.points
        total = sum(points.values())
        return points[WorkGroup.TOOLS] / total if total else 0

    def finding(self) -> WorkFinding | None:
        target = self.policy.capped_target
        if target is None or self.tool_share <= target.most_point_share_of_the_week:
            return None
        week_count = min(self.recent_week_count, len(self.full_weeks))
        weeks = CountedNoun(count=week_count, singular="full week").text
        return WorkFinding(
            id="share-of-own-tools",
            week=self.monday,
            title=f"Your own tools are about {self.tool_share:.0%} of the merged code",
            text=(
                f"In the last {weeks} your own tools were about {self.tool_share:.0%} "
                "of the merged code, by size. You have now chosen "
                f"{target.most_point_share_of_the_week:.0%} as the limit."
            ),
            evidence=(
                f"The points of {self.change_count} merged pull requests. The limit is "
                "new, so these weeks did not break it. Another explanation: only "
                "merged code is counted. Reading, writing papers, experiments and "
                "private repositories are not seen, and tool work is merged faster "
                "because it needs no other person."
            ),
            basis=self.basis_of(case_count=self.change_count),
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
        usual_wait, longer_wait, long_wait = (
            RoughWait(days=max(1, math.ceil(waits.value_at(share=share)))).text
            for share in (0.5, 0.75, 0.9)
        )
        return WorkFinding(
            id="wait-for-others",
            week=self.monday,
            title=f"After {long_wait} without a merge, ask",
            text=(
                f"In {repository.name}, half of your pull requests are merged within "
                f"{usual_wait} after your last commit, and "
                f"nine of ten within {long_wait}. A longer wait is not usual "
                "there, so a question is fair."
            ),
            evidence=(
                f"{len(waits.values)} pull requests that somebody else merged in the "
                f"last {self.looked_back.days} days; three of four within "
                f"{longer_wait}. Only merged ones are seen, so "
                "the ones still waiting are missing here. Another explanation for a "
                "long wait: the reviewer asked for something and it is your turn."
            ),
            basis=FindingBasis.MEASURED,
            confidence=FindingConfidence.MEDIUM,
            try_this=(
                f"Write one friendly line to the reviewer after {long_wait}, "
                "not earlier and not much later."
            ),
        )
