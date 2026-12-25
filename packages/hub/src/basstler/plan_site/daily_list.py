"""
The day's short list as it is written to a file, private to the owner.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from basstler.json_model import ValidatedJSONModel
from basstler.plan.work_classification import WorkKind
from basstler.plan_site.recommendations import RankingFinding
from basstler.recommender.assessed_task import AssessedTask
from basstler.recommender.benefit_order import FeatureContribution, WorkFeature
from basstler.recommender.day_plan import (
    DayPlan,
    DayPlanEntry,
    FindOutQuestion,
    ListingReason,
)
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitSize,
    EvidenceBasis,
)
from basstler.recommender.work_order import OrderStrategy, PlacingReason


class UnjudgedBenefit(StrEnum):
    """
    What stands where nobody judged how much work helps someone.
    """

    UNKNOWN = "unknown"
    """
    No judgement, which is not the same as no help.
    """


class EntryReason(ValidatedJSONModel):
    """
    One feature that moves an entry in the benefit order.
    """

    feature: Beneficiary | WorkFeature
    """
    The feature; a beneficiary stands for the benefit to it.
    """

    amount: float
    """
    What it adds to the entry's score, negative when it counts against it.
    """

    explanation: str
    """
    Why, in one sentence.
    """

    basis: EvidenceBasis | None
    """
    What a benefit rests on, ``None`` for a feature that is no judgement.
    """

    evidence_url: str | None
    """
    Where the evidence is recorded, ``None`` when nothing records it.
    """

    counter_argument: str | None
    """
    What speaks against the judged benefit, ``None`` for a feature that is no judgement.
    """

    @classmethod
    def from_contribution(
        cls, *, contribution: FeatureContribution, task: AssessedTask
    ) -> EntryReason:
        """
        :param contribution: How far a feature moves the task.
        :param task: The task.
        :return: The reason as written.
        """
        return cls(
            feature=contribution.feature,
            amount=round(contribution.amount, 3),
            explanation=contribution.explanation,
            basis=contribution.basis,
            evidence_url=contribution.evidence_url,
            counter_argument=next(
                (
                    benefit.counter_argument
                    for benefit in task.benefits
                    if benefit.beneficiary == contribution.feature
                ),
                None,
            ),
        )


class EntryEffort(ValidatedJSONModel):
    """
    What an entry takes.
    """

    size_bucket_name: str | None
    """
    The policy's size bucket, ``None`` when nothing sizes the entry.
    """

    points: int | None
    """
    The points it takes, 0 for one click, ``None`` when unknown; the reasons then say
    what it counts as.
    """


class DailyListEntry(ValidatedJSONModel):
    """
    One entry of the day's list.
    """

    order: int
    """
    Its place on the list, 1 for the first.
    """

    title: str
    """
    What the work is.
    """

    focus_area_name: str | None
    """
    The area it counts for, ``None`` when nothing says.
    """

    kind: WorkKind | None
    """
    What the work does to the code, ``None`` when nothing says; an issue is a bug only
    when labelled as one.
    """

    effort: EntryEffort
    """
    What it takes.
    """

    reasons: tuple[EntryReason, ...]
    """
    What moves it in the benefit order, furthest first, whichever order proposed it.
    """

    helps: dict[Beneficiary, BenefitSize | UnjudgedBenefit]
    """
    How much it helps each beneficiary.
    """

    actionable_because: str
    """
    Why the owner can act on it now.
    """

    listed_because: ListingReason
    """
    Why the list took it.
    """

    placed_because: PlacingReason
    """
    What put it before the next work the list could have taken, by the order that
    :attr:`proposed_by` names.
    """

    question: FindOutQuestion | None
    """
    What to find out, ``None`` for an entry to work on.
    """

    start_command: str | None
    """
    The command that starts it, ``None`` for an issue.
    """

    page_url: str
    """
    The page showing it.
    """

    proposed_by: OrderStrategy
    """
    The strategy that proposed it, kept to compare strategies and not shown to the
    owner.
    """

    @classmethod
    def from_plan_entry(cls, *, entry: DayPlanEntry, place: int) -> DailyListEntry:
        """
        :param entry: An entry about a :class:`~basstler.plan_site.published_task.PublishedTask`.
        :param place: Its place on the list, 1 for the first.
        :return: The entry as written.
        """
        task = entry.task
        published = task.root_persistent_entity.published
        return cls(
            order=place,
            title=task.title,
            focus_area_name=task.focus_area_name,
            kind=task.known_kind,
            effort=EntryEffort(
                size_bucket_name=(
                    None
                    if task.known_size_bucket is None
                    else task.known_size_bucket.name
                ),
                points=task.ledger_points if task.is_effort_known else None,
            ),
            reasons=tuple(
                EntryReason.from_contribution(contribution=contribution, task=task)
                for contribution in entry.contributions
            ),
            helps={
                beneficiary: size or UnjudgedBenefit.UNKNOWN
                for beneficiary, size in task.sizes_by_beneficiary.items()
            },
            actionable_because=task.actionable_because,
            listed_because=entry.listed_because,
            placed_because=entry.placed_because,
            question=entry.question,
            start_command=published.command,
            page_url=published.page_url,
            proposed_by=entry.proposed_by,
        )


class DailyList(ValidatedJSONModel):
    """
    One day's list and what it leaves out.
    """

    day: date
    """
    The day it is for.
    """

    findings: tuple[RankingFinding, ...]
    """
    What the owner has to know or fix, passed deadlines leading.
    """

    shown: int
    """
    How many entries it holds.
    """

    ready_or_waiting: int
    """
    How much work the ranking holds: what is ready, and what waits on someone else.

    Work that is deferred, handed over or waits on the owner's own work is in no
    ranking.
    """

    hidden: dict[str, int]
    """
    How much of :attr:`ready_or_waiting` is not on the list, by why.
    """

    entries: tuple[DailyListEntry, ...]
    """
    The entries, in the order to take them.
    """

    @classmethod
    def from_day_plan(cls, *, plan: DayPlan) -> DailyList:
        """
        :param plan: A list of :class:`~basstler.plan_site.published_task.PublishedTask` entries.
        :return: The list as written.
        """
        return cls(
            day=plan.day,
            findings=tuple(
                RankingFinding.from_exception(exception=finding)
                for finding in plan.findings
            ),
            shown=len(plan.entries),
            ready_or_waiting=plan.ready_or_waiting_count,
            hidden={
                reason.value: count for reason, count in plan.hidden_counts.items()
            },
            entries=tuple(
                DailyListEntry.from_plan_entry(entry=entry, place=place)
                for place, entry in enumerate(plan.entries, start=1)
            ),
        )
