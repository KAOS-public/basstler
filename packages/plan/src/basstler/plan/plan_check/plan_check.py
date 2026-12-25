"""
Checking every plan of a notes branch at once.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property

from basstler.github.pull_request_source import PullRequestSource
from basstler.json_model import ValidatedJSONModel
from basstler.plan.model import ItemStatus
from basstler.plan.plan_check.answers import PlanCheckAnswers
from basstler.plan.plan_check.default_branch import DefaultBranch
from basstler.plan.plan_check.faults import (
    ClosedPullRequestFinder,
    DroppedItemFinder,
    FaultFinder,
    FoldedWorkFinder,
    GoneNameFinder,
    PlannedTwiceFinder,
    SameTitleFinder,
)
from basstler.plan.plan_check.finding import Finding, SimilarChange
from basstler.plan.plan_check.similar_changes import ReadingList
from basstler.plan.plan_check.waits import (
    BranchBlockerFinder,
    ItemWaitFinder,
    PullRequestWaitFinder,
)
from basstler.plan.plan_check.written_items import WrittenItem, WrittenPlans

# %% the result


class PlanCheckReport(ValidatedJSONModel):
    """
    What a check of every plan found, and what it did not look at.
    """

    checked_item_count: int
    """
    How many open items were checked.
    """

    findings: tuple[Finding, ...]
    """
    The faults found.
    """

    to_read: tuple[SimilarChange, ...]
    """
    Items a landed change may have overtaken, for a reader to compare.
    """

    items_not_checked: tuple[str, ...]
    """
    The open items whose work lands in another repository, which was not read.
    """

    pull_requests_not_read: str | None
    """
    Why GitHub did not answer about the repository's pull requests, so no fault they
    show was looked for; ``None`` where it did.
    """

    @property
    def text(self) -> str:
        """
        The report as printed.
        """
        repairs = sum(finding.repair is not None for finding in self.findings)
        lines = [
            f"Your plans: {self.checked_item_count} open items checked, {repairs} safe "
            f"repairs, {len(self.findings) - repairs} proposals, {len(self.to_read)} "
            f"items to read, {len(self.items_not_checked)} not checked",
            *(finding.text for finding in self.findings),
        ]
        if self.to_read:
            lines += [
                "To read: did the change do some of the item's work?",
                *(similar.text for similar in self.to_read),
            ]
        if self.items_not_checked:
            lines.append(
                "Not checked, as they land in another repository: "
                + ", ".join(self.items_not_checked)
            )
        if self.pull_requests_not_read is not None:
            lines.append(f"Pull requests were not read: {self.pull_requests_not_read}")
        return "\n".join(lines)


# %% the check


@dataclass(frozen=True, kw_only=True)
class PlanCheck:
    """
    A check of a notes branch's plans against one repository's default branch.
    """

    plans: WrittenPlans
    """
    The plans.
    """

    default_branch: DefaultBranch
    """
    The default branch the plans' items land on.
    """

    pull_request_source: PullRequestSource
    """
    Where the repository's pull requests are read from.
    """

    reading_list_length: int = 25
    """
    How many items a reader is given to compare.
    """

    @cached_property
    def open_items(self) -> tuple[WrittenItem, ...]:
        """
        Every item of the repository that is not done.
        """
        return tuple(
            item
            for item in self.plans.items
            if item.item.status is not ItemStatus.DONE
            and item.repository == self.default_branch.repository
        )

    @property
    def finders_of_deferred_items(self) -> tuple[FaultFinder, ...]:
        """
        What finds faults in every open item, deferred ones included.
        """
        return (
            SameTitleFinder(default_branch=self.default_branch),
            DroppedItemFinder(default_branch=self.default_branch),
        )

    @property
    def finders(self) -> tuple[FaultFinder, ...]:
        """
        What finds faults in the items that are not deferred.
        """
        return (
            BranchBlockerFinder(default_branch=self.default_branch),
            PlannedTwiceFinder(default_branch=self.default_branch),
            GoneNameFinder(default_branch=self.default_branch),
        )

    @property
    def finders_reading_pull_requests(self) -> tuple[FaultFinder, ...]:
        """
        What finds the faults only GitHub can show.
        """
        return (
            FoldedWorkFinder(
                default_branch=self.default_branch,
                pull_request_source=self.pull_request_source,
            ),
            ClosedPullRequestFinder(
                default_branch=self.default_branch,
                pull_request_source=self.pull_request_source,
            ),
            PullRequestWaitFinder(
                default_branch=self.default_branch,
                pull_request_source=self.pull_request_source,
            ),
            ItemWaitFinder(
                default_branch=self.default_branch,
                pull_request_source=self.pull_request_source,
                plans=self.plans,
            ),
        )

    def report(self, *, answers: PlanCheckAnswers) -> PlanCheckReport:
        """
        :param answers: What was said of earlier reports.
        :return: What the check finds that was not said no to.
        """
        active = tuple(
            item
            for item in self.open_items
            if item.item.status is not ItemStatus.DEFERRED
        )
        not_started = tuple(
            item for item in active if item.item.pull_request_number is None
        )
        unreadable = self.pull_request_source.read_failure_of(
            repository=self.default_branch.repository
        )
        finders = self.finders + (
            () if unreadable else self.finders_reading_pull_requests
        )
        findings = [
            finding
            for finder in self.finders_of_deferred_items
            for finding in finder.find(items=self.open_items)
        ] + [finding for finder in finders for finding in finder.find(items=active)]
        to_read = ReadingList(default_branch=self.default_branch).changes_to_read(
            items=not_started
        )
        return PlanCheckReport(
            checked_item_count=len(self.open_items),
            findings=answers.unanswered(reports=findings),
            to_read=answers.unanswered(reports=to_read)[: self.reading_list_length],
            items_not_checked=tuple(
                item.reference.text
                for item in self.plans.items
                if item.item.status is not ItemStatus.DONE
                and item.repository != self.default_branch.repository
            ),
            pull_requests_not_read=str(unreadable) if unreadable else None,
        )
