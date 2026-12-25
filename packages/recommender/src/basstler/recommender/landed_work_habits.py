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
from basstler.recommender.owner_identity import MergeCredit
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.spread import Spread
from basstler.recommender.wording import CountedNoun, RoughWait
from basstler.recommender.work_findings import (
    FindingBasis,
    FindingConfidence,
    WorkFinding,
)
from basstler.recommender.work_habit import CalendarWeek, WorkHabit
from basstler.recommender.work_past import MergedPullRequest, WorkGroup

# %% where the effort goes


@dataclass(frozen=True, kw_only=True)
class MergedPoints:
    """
    Some merged pull requests in points.
    """

    merges: tuple[MergedPullRequest, ...]
    """
    The pull requests.
    """

    policy: PriorityPolicy
    """
    The policy with the size buckets.
    """

    @cached_property
    def share_by_group(self) -> dict[WorkGroup, float]:
        """
        The part each kind of work has in the points, without the kinds that have none.
        """
        points = {
            group: sum(
                self.policy.size_bucket_holding(
                    changed_line_count=merged.hand_written_line_count
                ).points
                for merged in self.merges
                if merged.group is group
            )
            for group in WorkGroup
        }
        total = sum(points.values())
        return {group: count / total for group, count in points.items() if count}

    @property
    def tool_share(self) -> float:
        """
        The part of the own tools, 0 without any.
        """
        return self.share_by_group.get(WorkGroup.TOOLS, 0)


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

    def _recent_points(self, *, merges: tuple[MergedPullRequest, ...]) -> MergedPoints:
        """
        :param merges: Merged pull requests.
        :return: Those of the weeks looked at that hold lines written by hand.
        """
        recent_weeks = self.full_weeks[-self.recent_week_count :]
        return MergedPoints(
            merges=tuple(
                merged
                for merged in merges
                if CalendarWeek.holding(moment=merged.landed_at) in recent_weeks
                and merged.hand_written_line_count > 0
            ),
            policy=self.policy,
        )

    @cached_property
    def readable_work(self) -> MergedPoints:
        """
        What was merged in them where it can be read.
        """
        return self._recent_points(merges=self.past.changes)

    @cached_property
    def all_work(self) -> MergedPoints:
        """
        What was merged in them anywhere.
        """
        return self._recent_points(
            merges=(*self.past.changes, *self.past.merged_elsewhere)
        )

    @property
    def _counted_text(self) -> str:
        """
        Which pull requests are counted, and what those without their commits change.
        """
        count = len(self.all_work.merges)
        elsewhere_count = count - len(self.readable_work.merges)
        merged = CountedNoun(count=count, singular="merged pull request").text
        session_count = sum(
            change.merge_credit is MergeCredit.SESSION_COMMITS
            for change in self.all_work.merges
        )
        rule = (
            "Yours is one you opened where you or an assistant wrote a commit; "
            f"in {session_count} of them only an assistant did."
        )
        if not elsewhere_count:
            return f"{merged}. {rule} What cannot be read is not counted."
        return (
            f"{merged}, {elsewhere_count} of them known only from the list of pull "
            f"requests, not from their commits. {rule} "
            "Without these your own tools would be "
            f"{self.readable_work.tool_share:.0%}."
        )

    def finding(self) -> WorkFinding | None:
        target = self.policy.capped_target
        if (
            target is None
            or self.all_work.tool_share <= target.most_point_share_of_the_week
        ):
            return None
        tool_share = f"{self.all_work.tool_share:.0%}"
        week_count = min(self.recent_week_count, len(self.full_weeks))
        weeks = CountedNoun(count=week_count, singular="full week").text
        shares = ", ".join(
            f"{group} {share:.0%}"
            for group, share in self.all_work.share_by_group.items()
        )
        return WorkFinding(
            id="share-of-own-tools",
            week=self.monday,
            title=f"Your own tools are about {tool_share} of the merged code",
            text=(
                f"In the last {weeks} your own tools were about {tool_share} of the "
                "merged code, by points. You have now chosen "
                f"{target.most_point_share_of_the_week:.0%} as the limit."
            ),
            evidence=(
                f"By points: {shares}. {self._counted_text} The limit is new, so these "
                "weeks did not break it. Points say what was merged, not your hours: "
                "an assistant may have written much of it. Reading, writing papers and "
                "experiments are not seen, and tool work is merged faster because it "
                "needs no other person."
            ),
            basis=self.basis_of(case_count=len(self.all_work.merges)),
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
            try_this=f"Write one friendly line to the reviewer after {long_wait}.",
        )
