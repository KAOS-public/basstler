"""
Making the corrections of plans and their tracking issues that need no one's word.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property

from basstler.github.client import GitHubClient
from basstler.personal_notes.branch import NotesBranchWriter
from basstler.plan.plan_check.finding import FailedRead, NotChecked
from basstler.plan.plan_check.plan_check import PlanCheck
from basstler.plan.plan_check.plan_fixes import (
    CorrectedPlan,
    EndedWaitFixer,
    LandedSuccessorFixer,
    PlanFix,
)
from basstler.plan.plan_check.tracking_issue_fixes import (
    ClosingFixer,
    ReopeningFixer,
    TrackingIssueFix,
)


@dataclass(frozen=True, kw_only=True)
class PlanFixing:
    """
    Every correction of the plans of a notes branch that a program can make alone.
    """

    check: PlanCheck
    """
    What the plans hold and what became of the work they name.
    """

    client: GitHubClient
    """
    Where issues are read and written.
    """

    @cached_property
    def failed_reads(self) -> tuple[FailedRead, ...]:
        """
        What the corrections need and could not be read; none is made then.
        """
        return tuple(self.check.failed_reads)

    @cached_property
    def outcomes(self) -> tuple[PlanFix | TrackingIssueFix | NotChecked, ...]:
        """
        What each fixer says of the plans, those that cannot be read left out.
        """
        if self.failed_reads:
            return self.failed_reads
        states = self.check.work_states
        return (
            *(
                outcome
                for item in self.check.plans.items
                for fixer in (
                    EndedWaitFixer(states=states),
                    LandedSuccessorFixer(states=states),
                )
                for outcome in fixer.fixes(item=item)
            ),
            *ReopeningFixer(check=self.check, reader=self.client).fixes(),
            *ClosingFixer(check=self.check, reader=self.client).fixes(),
        )

    @property
    def corrected_plans(self) -> tuple[CorrectedPlan, ...]:
        """
        One edit for each plan with corrections.
        """
        fixes: dict[str, list[PlanFix]] = defaultdict(list)
        for outcome in self.outcomes:
            if isinstance(outcome, PlanFix):
                fixes[outcome.item.plan_id].append(outcome)
        return tuple(
            CorrectedPlan(plan_identifier=identifier, fixes=tuple(of_plan))
            for identifier, of_plan in fixes.items()
        )

    @property
    def issue_fixes(self) -> tuple[TrackingIssueFix, ...]:
        """
        The corrections of tracking issues.
        """
        return tuple(
            outcome
            for outcome in self.outcomes
            if isinstance(outcome, TrackingIssueFix)
        )

    @property
    def preview(self) -> Iterator[str]:
        """
        What :meth:`write` would do: the message and the change of each commit, and each
        issue's line.
        """
        plans = self.check.plans
        for plan in self.corrected_plans:
            yield plan.message
            yield plan.difference(git=plans.git, commit=plans.commit.object_hash)
        yield from (fix.text for fix in self.issue_fixes)

    def write(self, *, writer: NotesBranchWriter) -> None:
        """
        Make the corrections, in one commit for each plan.

        :param writer: What saves the plans.
        """
        for plan in self.corrected_plans:
            writer.write(edit=plan, message=plan.message)
        for fix in self.issue_fixes:
            self.client.send(write=fix.write)
