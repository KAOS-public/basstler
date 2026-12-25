"""
Plans and their tracking issues that do not fit each other.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from basstler.class_property import classproperty
from basstler.github.issue import AuthoredIssue
from basstler.github.tooling_labels import GitHubLabel
from basstler.plan.model import ManifestKey, PlanManifest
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

    @staticmethod
    def recorded_number(*, manifest: PlanManifest) -> int | None:
        """
        :param manifest: A plan.
        :return: The number of its tracking issue, ``None`` where it records none.
        """
        return manifest.content.get(ManifestKey.TRACKING_ISSUE.key)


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

    def find(self, *, plans: OpenPlans) -> Iterator[Outcome]:
        tracked: dict[int | None, list[str]] = defaultdict(list)
        for plan in plans.written.plans:
            if (
                plan.manifest.default_repository == plans.repository
                and plan.has_open_items
            ):
                number = self.recorded_number(manifest=plan.manifest)
                tracked[number].append(plan.manifest.identifier)
        not_open = tracked.keys() - {
            None,
            *(issue.number for issue in self.open_issues),
        }
        for number in sorted(not_open):
            yield self.finding(
                part=", ".join(tracked[number]),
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

    def find(self, *, plans: OpenPlans) -> Iterator[Outcome]:
        recorded = {
            self.recorded_number(manifest=plan.manifest)
            for plan in plans.written.plans
            if plan.manifest.default_repository == plans.repository
        } | {
            self.recorded_number(manifest=stored.manifest)
            for stored in plans.written.unreadable
            if isinstance(stored.content, dict)
        }
        opening = f"[{GitHubLabel.PLAN_TRACKING}] "
        for issue in self.open_issues:
            if not issue.title.startswith(opening) or issue.number in recorded:
                continue
            yield self.finding(
                part=issue.title.removeprefix(opening),
                evidence=(
                    Evidence(
                        quote=issue.title,
                        address=plans.repository.issue_url(number=issue.number),
                    ),
                ),
            )
