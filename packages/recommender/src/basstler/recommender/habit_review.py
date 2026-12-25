"""
Every habit looked for in the past of the owner's work, the most important one leading.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.recommender.finishing_habits import (
    HalfFinishedWork,
    IdeasThatWait,
    StopsInTheFirstDays,
)
from basstler.recommender.idea_habits import NewIdeasAroundQuiet
from basstler.recommender.landed_work_habits import (
    ShareOfOwnTools,
    WaitForOthers,
)
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.work_findings import WorkFindings
from basstler.recommender.work_habit import WorkHabit
from basstler.recommender.work_past import WorkPast


@dataclass(frozen=True, kw_only=True)
class HabitReview:
    """
    Looks for every habit in one past.
    """

    past: WorkPast
    """
    The past.
    """

    policy: PriorityPolicy
    """
    The owner's policy.
    """

    @property
    def habits(self) -> tuple[WorkHabit, ...]:
        """
        What is looked for: bringing work to an end first, and last what may turn out
        not to be shown.
        """
        return (
            HalfFinishedWork(past=self.past),
            StopsInTheFirstDays(past=self.past),
            ShareOfOwnTools(past=self.past, policy=self.policy),
            IdeasThatWait(past=self.past),
            WaitForOthers(past=self.past),
            NewIdeasAroundQuiet(past=self.past),
        )

    def findings(self) -> WorkFindings:
        """
        :return: What the past shows, the most important first; nothing without a piece.
        """
        if not self.past.pieces:
            return WorkFindings()
        found = (habit.finding() for habit in self.habits)
        return WorkFindings(
            findings=tuple(finding for finding in found if finding is not None)
        )
