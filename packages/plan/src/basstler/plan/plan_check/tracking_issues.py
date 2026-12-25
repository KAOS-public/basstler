"""
Plans and their tracking issues that do not fit each other.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from basstler.class_property import classproperty
from basstler.github.issue import AuthoredIssue
from basstler.github.repository import IssueReference
from basstler.github.tooling_labels import GitHubLabel
from basstler.plan.plan_check.faults import FaultFinder
from basstler.plan.plan_check.finding import Certainty, Evidence, FaultKind, Outcome
from basstler.plan.plan_check.written_plans import OpenPlans


@dataclass(frozen=True, kw_only=True)
class TrackingIssueFinder(FaultFinder):
    """
    Finds a fault between the plans and the repository's open issues.
    """

    open_issues: Sequence[AuthoredIssue]
    """
    Every open issue of the repository.
    """


@dataclass(frozen=True, kw_only=True)
class ClosedTrackingIssueFinder(TrackingIssueFinder):
    """
    Finds issues that are not open and track plans with open items.
    """

    @classproperty
    def kind(cls) -> FaultKind:
        return FaultKind.TRACKING_ISSUE_CLOSED

    @classproperty
    def proposal(cls) -> str:
        return "Open the issue again, or drop what is left of the plan."

    def plans_by_closed_issue(self, *, plans: OpenPlans) -> dict[int, list[str]]:
        """
        :param plans: The plans.
        :return: The ids of the plans with open items that each issue tracks which is
            not open, by its number.
        """
        open_numbers = {issue.number for issue in self.open_issues}
        tracked: dict[int, list[str]] = defaultdict(list)
        for plan in plans.written.plans:
            issue = plan.manifest.tracking_issue
            if (
                issue is not None
                and issue.repository == plans.repository
                and issue.number not in open_numbers
                and plan.has_open_items
            ):
                tracked[issue.number].append(plan.manifest.identifier)
        return dict(sorted(tracked.items()))

    def find(self, *, plans: OpenPlans) -> Iterator[Outcome]:
        for number, identifiers in self.plans_by_closed_issue(plans=plans).items():
            yield self.finding(
                part=", ".join(identifiers),
                evidence=(
                    Evidence(
                        quote=f"#{number} is not among the open issues",
                        address=plans.repository.issue_url(number=number),
                    ),
                ),
                certainty=Certainty.CERTAIN,
            )


@dataclass(frozen=True, kw_only=True)
class IssueWithoutPlanFinder(TrackingIssueFinder):
    """
    Finds open tracking issues that no plan records.
    """

    @classproperty
    def kind(cls) -> FaultKind:
        return FaultKind.TRACKING_ISSUE_WITHOUT_PLAN

    @classproperty
    def proposal(cls) -> str:
        return "Close it, unless its plan is kept in other notes than these."

    @classproperty
    def title_opening(cls) -> str:
        """
        What the title of every tracking issue opens with.
        """
        return f"[{GitHubLabel.PLAN_TRACKING}] "

    def issues_without_plan(self, *, plans: OpenPlans) -> Iterator[AuthoredIssue]:
        """
        :param plans: The plans.
        :return: The open tracking issues none of them records, without those named
            after a plan that cannot be read.
        """
        recorded = {
            plan.manifest.tracking_issue
            for plan in plans.written.plans
            if plan.manifest.tracking_issue is not None
        }
        unreadable = {
            f"{self.title_opening}{stored.identifier}"
            for stored in plans.written.unreadable
        }
        return (
            issue
            for issue in self.open_issues
            if issue.title.startswith(self.title_opening)
            and IssueReference(repository=plans.repository, number=issue.number)
            not in recorded
            and issue.title not in unreadable
        )

    def find(self, *, plans: OpenPlans) -> Iterator[Outcome]:
        for issue in self.issues_without_plan(plans=plans):
            yield self.finding(
                part=issue.title.removeprefix(self.title_opening),
                evidence=(
                    Evidence(
                        quote=issue.title,
                        address=plans.repository.issue_url(number=issue.number),
                    ),
                ),
            )
