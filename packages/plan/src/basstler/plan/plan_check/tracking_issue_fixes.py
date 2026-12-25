"""
The tracking issues that are opened again or closed without a question.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass

from basstler.github.client import GitHubReader
from basstler.github.issue import (
    IssueClosing,
    IssueEvent,
    IssueEventKind,
    IssueReopening,
    IssueStateChange,
)
from basstler.github.repository import IssueReference
from basstler.plan.plan_check.finding import FailedRead, NotChecked
from basstler.plan.plan_check.plan_check import PlanCheck

# %% one correction


@dataclass(frozen=True, kw_only=True)
class TrackingIssueFix:
    """
    One change of a tracking issue, and why it is right.
    """

    write: IssueStateChange
    """
    The change.
    """

    reason: str
    """
    Why, as a person is told.
    """

    @property
    def text(self) -> str:
        """
        The line a person is told it by.
        """
        address = self.write.repository.issue_url(number=self.write.number)
        return (
            f"#{self.write.number} is set {self.write.state}: {self.reason} ({address})"
        )


# %% what finds them


@dataclass(frozen=True, kw_only=True)
class TrackingIssueFixer(ABC):
    """
    Tells which tracking issues are certainly in the wrong state.

    Of any other the check keeps asking.
    """

    check: PlanCheck
    """
    The check that finds the issues.
    """

    reader: GitHubReader
    """
    Where an issue's events are read from.
    """

    @abstractmethod
    def fixes(self) -> Iterator[TrackingIssueFix | NotChecked]:
        """
        :return: The corrections, and what they would need to know and do not.
        """

    def state_events(self, *, number: int) -> tuple[IssueEvent, ...] | FailedRead:
        """
        :param number: An issue's number.
        :return: Each closing and opening again of it, oldest first, or why they are not
            known.
        """
        repository = self.check.default_branch.repository
        path = f"/{repository.issue_events_path(number=number)}"
        failure = self.reader.attempt_get(path=path).failure
        if failure is not None:
            return FailedRead(subject=f"events of #{number}", reason=str(failure))
        events = (
            IssueEvent.from_json(data=entry)
            for entry in self.reader.get_entries(path=path)
        )
        return tuple(event for event in events if event.kind in set(IssueEventKind))


@dataclass(frozen=True, kw_only=True)
class ReopeningFixer(TrackingIssueFixer):
    """
    Opens the issue of a plan with open items again where a commit closed it.
    """

    def fixes(self) -> Iterator[TrackingIssueFix | NotChecked]:
        closed = self.check.closed_tracking_issues.plans_by_closed_issue(
            plans=self.check.open_plans
        )
        repository = self.check.default_branch.repository
        for number, identifiers in closed.items():
            events = self.state_events(number=number)
            if isinstance(events, FailedRead):
                yield events
                continue
            if not events or events[-1].commit is None:
                continue
            yield TrackingIssueFix(
                write=IssueReopening(repository=repository, number=number),
                reason=f"commit {events[-1].commit.object_hash[:10]} closed it, and "
                f"{', '.join(identifiers)} has open items",
            )


@dataclass(frozen=True, kw_only=True)
class ClosingFixer(TrackingIssueFixer):
    """
    Closes the issue of a plan that ended here, unless someone closed or opened it
    before.
    """

    def fixes(self) -> Iterator[TrackingIssueFix | NotChecked]:
        repository = self.check.default_branch.repository
        listed = self.check.plans.listed_identifiers
        for issue in self.check.issues_without_plan.issues_without_plan(
            plans=self.check.open_plans
        ):
            removed = self.check.history.removed_plan(
                tracking_issue=IssueReference(
                    repository=repository, number=issue.number
                )
            )
            if (
                removed is None
                or not removed.has_ended
                or removed.manifest.identifier in listed
            ):
                continue
            events = self.state_events(number=issue.number)
            if isinstance(events, FailedRead):
                yield events
                continue
            if events:
                continue
            yield TrackingIssueFix(
                write=IssueClosing(repository=repository, number=issue.number),
                reason=f"a save removed {removed.manifest.identifier}, the plan it "
                "tracks",
            )
