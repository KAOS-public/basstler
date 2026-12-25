"""
Checking every plan of a notes branch at once.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from functools import cached_property

from basstler.github.pull_request_source import PullRequestSource
from basstler.json_model import ValidatedJSONModel
from basstler.plan.plan_check.answers import PlanCheckAnswers
from basstler.plan.plan_check.dates import PassedDateFinder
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
from basstler.plan.plan_check.finding import (
    FailedRead,
    Finding,
    NotChecked,
    Outcome,
    SimilarChange,
)
from basstler.plan.plan_check.plan_history import PlanHistory
from basstler.plan.plan_check.similar_changes import ReadingList
from basstler.plan.plan_check.tracking_issues import (
    ClosedTrackingIssueFinder,
    IssueWithoutPlanFinder,
)
from basstler.plan.plan_check.waits import (
    BranchBlockerFinder,
    GoneItemFinder,
    ItemWaitFinder,
    PullRequestWaitFinder,
)
from basstler.plan.plan_check.written_plans import OpenPlans, WrittenPlans

# %% the result


class PlanCheckReport(ValidatedJSONModel):
    """
    What a check of every plan found, and what it did not look at.
    """

    checked_item_count: int
    """
    How many open items were checked.
    """

    checked_section_count: int
    """
    How many other texts were: descriptions, waves, tracks and roadmap entries.
    """

    findings: tuple[Finding, ...]
    """
    The faults found.
    """

    to_read: tuple[SimilarChange, ...]
    """
    Items a landed change may have overtaken, for a reader to compare.
    """

    not_checked: tuple[NotChecked, ...]
    """
    What may be about another repository, which was not read, or is nothing GitHub
    knows.
    """

    failed_reads: tuple[FailedRead, ...]
    """
    What should have been read and could not be, so its faults may be missing.
    """

    @property
    def text(self) -> str:
        """
        The report as printed.
        """
        lines = [
            f"Your plans: {self.checked_item_count} open items and "
            f"{self.checked_section_count} other texts checked, "
            f"{len(self.findings)} findings, {len(self.to_read)} items to read, "
            f"{len(self.not_checked)} not checked, "
            f"{len(self.failed_reads)} reads failed",
            *(
                f"Could not be read, so faults may be missing: {failed.subject}: "
                f"{failed.reason}"
                for failed in self.failed_reads
            ),
            *(finding.text for finding in self.findings),
        ]
        if self.to_read:
            lines += [
                "To read: did the change do some of the item's work?",
                *(similar.text for similar in self.to_read),
            ]
        subjects: dict[str, list[str]] = defaultdict(list)
        for unchecked in self.not_checked:
            subjects[unchecked.reason].append(unchecked.subject)
        lines += [
            f"Not checked, {reason}: {', '.join(named)}"
            for reason, named in subjects.items()
        ]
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
    Where the repository's pull requests and issues are read from.
    """

    moment: datetime
    """
    When the plans are checked.
    """

    reading_list_length: int | None = 25
    """
    How many items a reader is given to compare, ``None`` for all there are.
    """

    @cached_property
    def open_plans(self) -> OpenPlans:
        """
        The parts of the plans the default branch can say something about.
        """
        return OpenPlans(written=self.plans, repository=self.default_branch.repository)

    @cached_property
    def history(self) -> PlanHistory:
        """
        What the plans held before.
        """
        return PlanHistory(git=self.plans.git, commit=self.plans.commit)

    @property
    def finders(self) -> tuple[FaultFinder, ...]:
        """
        What finds faults without GitHub.
        """
        return (
            SameTitleFinder(default_branch=self.default_branch),
            DroppedItemFinder(default_branch=self.default_branch),
            BranchBlockerFinder(default_branch=self.default_branch),
            PlannedTwiceFinder(default_branch=self.default_branch),
            GoneNameFinder(default_branch=self.default_branch, history=self.history),
            PassedDateFinder(default_branch=self.default_branch, moment=self.moment),
        )

    @property
    def finders_reading_pull_requests(self) -> tuple[FaultFinder, ...]:
        """
        What finds the faults only a pull request shows.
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
                history=self.history,
            ),
            GoneItemFinder(
                default_branch=self.default_branch,
                pull_request_source=self.pull_request_source,
                history=self.history,
            ),
        )

    @property
    def outcomes(self) -> Iterator[Outcome]:
        """
        What each finder says, and what could not be read.
        """
        if self.default_branch.git.cut_off_commits(
            self.default_branch.commit.object_hash, self.plans.commit.object_hash
        ):
            yield FailedRead(
                subject="the history",
                reason="this clone holds only its latest part: run "
                "`git fetch --unshallow`",
            )
        for finder in self.finders:
            yield from finder.find(plans=self.open_plans)
        repository = self.default_branch.repository
        unreadable = self.pull_request_source.read_failure_of(repository=repository)
        if unreadable is not None:
            yield FailedRead(
                subject=f"pull requests and issues of {repository}",
                reason=str(unreadable),
            )
            return
        for finder in self.finders_reading_pull_requests:
            yield from finder.find(plans=self.open_plans)
        yield from self.outcomes_of_tracking_issues

    @property
    def outcomes_of_tracking_issues(self) -> Iterator[Outcome]:
        """
        What the repository's open issues show.
        """
        repository = self.default_branch.repository
        issues = tuple(self.pull_request_source.open_issues(repository=repository))
        # A refused listing is empty too, and a plan's own issue should be in it.
        if not issues:
            yield FailedRead(
                subject=f"open issues of {repository}",
                reason="GitHub lists none, or refuses to",
            )
            return
        for finder in (
            ClosedTrackingIssueFinder(
                default_branch=self.default_branch, open_issues=issues
            ),
            IssueWithoutPlanFinder(
                default_branch=self.default_branch, open_issues=issues
            ),
        ):
            yield from finder.find(plans=self.open_plans)

    @property
    def parts_landing_elsewhere(self) -> Iterator[NotChecked]:
        """
        The open items and the other texts whose work lands in another repository.
        """
        for repository in self.open_plans.other_repositories:
            elsewhere = OpenPlans(written=self.plans, repository=repository)
            for part in elsewhere.parts:
                yield NotChecked(
                    subject=part.reference_text,
                    reason=f"as it lands in {repository}",
                )

    def report(self, *, answers: PlanCheckAnswers) -> PlanCheckReport:
        """
        :param answers: What was said of earlier reports.
        :return: What the check finds that was not said no to.
        """
        outcomes = tuple(self.outcomes)
        to_read = ReadingList(default_branch=self.default_branch).changes_to_read(
            items=[
                item
                for item in self.open_plans.active_items
                if item.item.pull_request_number is None
            ]
        )
        return PlanCheckReport(
            checked_item_count=len(self.open_plans.items),
            checked_section_count=len(self.open_plans.parts)
            - len(self.open_plans.active_items),
            findings=answers.unanswered(
                reports=[each for each in outcomes if isinstance(each, Finding)]
            ),
            to_read=answers.unanswered(reports=to_read)[: self.reading_list_length],
            not_checked=(
                *self.parts_landing_elsewhere,
                *dict.fromkeys(
                    each
                    for each in outcomes
                    if isinstance(each, NotChecked) and not isinstance(each, FailedRead)
                ),
            ),
            failed_reads=tuple(
                dict.fromkeys(each for each in outcomes if isinstance(each, FailedRead))
            ),
        )
