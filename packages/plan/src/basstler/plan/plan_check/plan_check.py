"""
Checking every plan of a notes branch at once.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from functools import cached_property

from basstler.github.issue import AuthoredIssue
from basstler.github.pull_request_source import PullRequestSource
from basstler.json_model import ValidatedJSONModel
from basstler.plan.plan_check.answers import PlanCheckAnswers
from basstler.plan.plan_check.dates import PassedDateFinder
from basstler.plan.plan_check.default_branch import DefaultBranch
from basstler.plan.plan_check.faults import (
    ClosedPullRequestFinder,
    DroppedItemFinder,
    FaultFinder,
    GoneNameFinder,
    PlannedTwiceFinder,
    SameTitleFinder,
)
from basstler.plan.plan_check.ended_work import EndedWorkFinder, WorkStates
from basstler.plan.plan_check.finding import (
    Certainty,
    EndedWorkMention,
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

    mentions: tuple[EndedWorkMention, ...]
    """
    The sentences that name ended work and do not say that they wait for it.
    """

    similar_changes: tuple[SimilarChange, ...]
    """
    Items a landed change may have overtaken, for a reader to compare.
    """

    not_checked: tuple[NotChecked, ...]
    """
    What may be about another repository, or could not be told, by why.
    """

    failed_reads: tuple[FailedRead, ...]
    """
    What should have been read and could not be, so its faults may be missing.
    """

    @property
    def certain(self) -> tuple[Finding, ...]:
        """
        Those of :attr:`findings` a field says itself.
        """
        return tuple(
            finding
            for finding in self.findings
            if finding.certainty is Certainty.CERTAIN
        )

    @property
    def text(self) -> str:
        """
        The report as printed.
        """
        to_read = [finding for finding in self.findings if finding not in self.certain]
        lines = [
            f"Your plans: {self.checked_item_count} open items and "
            f"{self.checked_section_count} other texts checked, "
            f"{len(self.certain)} certain, {len(to_read)} to read, "
            f"{len(self.similar_changes)} items to compare, "
            f"{len(self.not_checked)} not checked, "
            f"{len(self.failed_reads)} reads failed",
            *(
                f"Could not be read, so faults may be missing: {failed.subject}: "
                f"{failed.reason}"
                for failed in self.failed_reads
            ),
            *(finding.text for finding in (*self.certain, *to_read)),
        ]
        if self.mentions:
            lines.append(
                f"{len(self.mentions)} more sentences name ended work without saying "
                "they wait: `--all` lists them"
            )
        if self.similar_changes:
            lines += [
                "To compare: did the change do some of the item's work?",
                *(similar.text for similar in self.similar_changes),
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
            PlannedTwiceFinder(default_branch=self.default_branch),
            GoneNameFinder(default_branch=self.default_branch, history=self.history),
            PassedDateFinder(default_branch=self.default_branch, moment=self.moment),
        )

    @cached_property
    def open_issues(self) -> tuple[AuthoredIssue, ...]:
        """
        The repository's open issues, none where they cannot be read.
        """
        repository = self.default_branch.repository
        if self.pull_request_source.read_failure_of(repository=repository) is not None:
            return ()
        return tuple(self.pull_request_source.open_issues(repository=repository))

    @property
    def work_states(self) -> WorkStates:
        """
        What became of the work the plans name.
        """
        return WorkStates(
            default_branch=self.default_branch,
            pull_request_source=self.pull_request_source,
            open_issues=self.open_issues,
            history=self.history,
            plans=self.open_plans,
        )

    @property
    def failed_reads(self) -> Iterator[FailedRead]:
        """
        What all the finders need and could not be read.
        """
        if self.default_branch.git.cut_off_commits(
            self.default_branch.commit.object_hash, self.plans.commit.object_hash
        ):
            yield FailedRead(
                subject="the history",
                reason="this clone holds only its latest part: run "
                "`git fetch --unshallow`",
            )
        repository = self.default_branch.repository
        unreadable = self.pull_request_source.read_failure_of(repository=repository)
        if unreadable is not None:
            yield FailedRead(
                subject=f"pull requests and issues of {repository}",
                reason=str(unreadable),
            )
        # A refused listing is empty too, and a plan's own issue should be in it.
        elif not self.open_issues:
            yield FailedRead(
                subject=f"open issues of {repository}",
                reason="GitHub lists none, or refuses to",
            )

    @property
    def outcomes(self) -> Iterator[Outcome]:
        """
        What each finder says, and what could not be read.
        """
        yield from self.failed_reads
        for stored in self.plans.unreadable:
            yield NotChecked(
                subject=f"plan {stored.identifier}",
                reason=f"as it cannot be read: {'; '.join(stored.problems)}",
            )
        for finder in (*self.finders, *self.finders_reading_github):
            yield from finder.find(plans=self.open_plans)

    @property
    def finders_reading_github(self) -> Iterator[FaultFinder]:
        """
        What finds the faults only GitHub shows, nothing where it cannot be read.
        """
        repository = self.default_branch.repository
        if self.pull_request_source.read_failure_of(repository=repository) is not None:
            return
        yield ClosedPullRequestFinder(
            default_branch=self.default_branch,
            pull_request_source=self.pull_request_source,
        )
        yield EndedWorkFinder(
            default_branch=self.default_branch, states=self.work_states
        )
        if self.open_issues:
            yield self.closed_tracking_issues
            yield self.issues_without_plan

    @property
    def closed_tracking_issues(self) -> ClosedTrackingIssueFinder:
        """
        What finds the plans whose tracking issue is closed.
        """
        return ClosedTrackingIssueFinder(
            default_branch=self.default_branch, open_issues=self.open_issues
        )

    @property
    def issues_without_plan(self) -> IssueWithoutPlanFinder:
        """
        What finds the tracking issues of plans that are gone.
        """
        return IssueWithoutPlanFinder(
            default_branch=self.default_branch, open_issues=self.open_issues
        )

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
        similar_changes = ReadingList(
            default_branch=self.default_branch
        ).changes_to_read(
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
            mentions=answers.unanswered(
                reports=[
                    each for each in outcomes if isinstance(each, EndedWorkMention)
                ]
            ),
            similar_changes=answers.unanswered(reports=similar_changes)[
                : self.reading_list_length
            ],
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
