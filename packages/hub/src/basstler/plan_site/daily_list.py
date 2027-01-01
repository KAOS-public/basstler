"""
The day's short list as it is written to a file, private to the owner.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from basstler.json_model import ValidatedJSONModel
from basstler.plan.work_classification import WorkKind
from basstler.plan_site.recommendations import RankingFinding
from basstler.recommender.assessed_task import AssessedTask
from basstler.recommender.benefit_order import CountedFeature, FeatureContribution
from basstler.recommender.day_plan import (
    DayPlan,
    DayPlanEntry,
    FindOutQuestion,
    LeftOutReason,
    ListAccount,
    ListingReason,
    StandingEntry,
)
from basstler.recommender.goal_outlook import GoalOutlook
from basstler.recommender.goals import GoalFit, WorkResult
from basstler.recommender.owner_questions import OwnerQuestion
from basstler.recommender.page_answers import QuestionKind
from basstler.recommender.page_documents import PlainFinding
from basstler.recommender.plain_findings import FindingWords
from basstler.recommender.priority_policy import FALSE_LEFT_OUT
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitSize,
    EvidenceBasis,
)
from basstler.recommender.shown_days import ListedTask
from basstler.recommender.snoozed_work import ReturnCondition
from basstler.recommender.weekly_pace import WeeklyPace
from basstler.recommender.work_order import OrderStrategy, PlacingReason
from basstler.recommender.work_reference import WorkNamedInFile, WorkReferenceText
from basstler.recommender.work_state import WorkState
from basstler.recommender.work_task import TaskKind
from basstler.text_file import TextFile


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

    feature: CountedFeature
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
    The points it takes, 0 for one click, ``None`` when unknown.
    """

    minutes: int | None
    """
    How long it takes, ``None`` when nothing says.
    """

    unknown_size_text: str | None = None
    """
    What is said of the size while it is unknown, ``None`` otherwise.
    """


class ListedGoal(ValidatedJSONModel):
    """
    How something the owner aims at stands: a goal, or one piece of work with a day of
    its own.
    """

    goal_identifier: str | None
    """
    The goal, ``None`` for one piece of work.
    """

    title: str
    """
    What is wanted, in plain words.
    """

    focus_area_name: str | None
    """
    The area it is for, ``None`` when nothing says.
    """

    deadline: date
    """
    Its last day.
    """

    result: WorkResult | None
    """
    What it leaves behind, ``None`` while nobody said.
    """

    days_left: int
    """
    The days from the list's to :attr:`deadline`, below 0 once it is over.
    """

    start_by: date | None
    """
    The last day to begin what is open, ``None`` when nothing is.
    """

    open_points: int
    """
    The points known to be open.
    """

    ready_points: int
    """
    Those of them that can be done today.
    """

    unsized_count: int
    """
    How many open pieces nothing sizes, so that their points are guessed.
    """

    not_found_count: int
    """
    How many pieces nothing could be found of.
    """

    fits: GoalFit | None
    """
    Whether it still fits at the pace of the last weeks, ``None`` while that pace is not
    known or pieces were not found.
    """

    fits_as_planned: bool
    """
    Whether what is known to be open fits at the planned pace.
    """

    @property
    def name(self) -> str:
        """
        What it is called, without what its title says of it after a colon.
        """
        return self.title.partition(":")[0]

    @classmethod
    def from_outlook(cls, *, outlook: GoalOutlook) -> ListedGoal:
        """
        :param outlook: How an aim stands.
        :return: The same as written.
        """
        aim = outlook.aim
        return cls(
            goal_identifier=None if aim.goal is None else aim.goal.identifier,
            title=aim.title,
            focus_area_name=aim.focus_area_name,
            deadline=aim.deadline,
            result=aim.result,
            days_left=(aim.deadline - outlook.ledger.day).days,
            start_by=outlook.start_by,
            open_points=outlook.open_points,
            ready_points=outlook.ready_points,
            unsized_count=outlook.unsized_count,
            not_found_count=outlook.not_found_count,
            fits=outlook.fits,
            fits_as_planned=outlook.fits_as_planned,
        )


class ListedPace(ValidatedJSONModel):
    """
    How many points a week one area takes.
    """

    focus_area_name: str
    """
    The area.
    """

    planned: float
    """
    The points a week planned for it.
    """

    finished: WeeklyPace | None
    """
    Those it really finished in the last weeks, ``None`` when too few of them have
    finished work of it.
    """


class ListedQuestion(ValidatedJSONModel):
    """
    One question only the owner can answer.
    """

    kind: QuestionKind
    """
    What it settles.
    """

    title: str
    """
    What it is about, in plain words.
    """

    work: WorkNamedInFile | None
    """
    The work, ``None`` for a question about a goal.
    """

    goal_identifier: str | None
    """
    The goal, ``None`` for a question about a piece of work.
    """

    day: date | None
    """
    The day it is about, ``None`` without one.
    """

    proof_text: str | None
    """
    What makes it worth asking, ``None`` when nothing had to be found.
    """

    proof_url: str | None
    """
    Where that can be seen, ``None`` without a page.
    """

    is_landing_proven: bool = False
    """
    Whether the proof shows that the whole of the work was merged where it ends up.
    """

    holds_off_entry: bool = False
    """
    Whether the work would be on the day's list if the answer were known to be no.
    """

    returns_after: ReturnCondition | None = None
    """
    What work put off most likely waits for, ``None`` for any other question.
    """

    preference_identifier: str | None = None
    """
    The preference, ``None`` for a question about none.
    """

    @classmethod
    def from_question(cls, *, question: OwnerQuestion) -> ListedQuestion:
        """
        :param question: A question.
        :return: The same as written.
        """
        return cls(
            kind=question.kind,
            title=question.title,
            work=question.work,
            goal_identifier=question.goal_identifier,
            day=question.day,
            proof_text=question.proof_text,
            proof_url=question.proof_url,
            is_landing_proven=question.is_landing_proven,
            holds_off_entry=question.holds_off_entry,
            returns_after=question.returns_after,
            preference_identifier=question.preference_identifier,
        )


class AreaStates(ValidatedJSONModel):
    """
    How far the open work of one area is from an end.
    """

    focus_area_name: str | None
    """
    The area, ``None`` for work nothing gives one.
    """

    states: dict[WorkState, int]
    """
    How many pieces are in each state.
    """


class DailyListEntry(ValidatedJSONModel):
    """
    One entry of the day's list.
    """

    order: int
    """
    Its place on the list, 1 for the first.
    """

    work: WorkNamedInFile
    """
    The work, as every private input names it.
    """

    title: str
    """
    What the work is, in the owner's plain words where they gave any.
    """

    task_kind: TaskKind
    """
    What the owner does.
    """

    focus_area_name: str | None
    """
    The area it counts for, ``None`` when nothing says.
    """

    points_by_area: dict[str, float]
    """
    What it counts towards each area's week, also when its size is unknown.
    """

    is_area_judged: bool
    """
    Whether the owner's inputs give the area, rather than only the plan's own label.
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

    state: WorkState
    """
    How far it is from an end.
    """

    goal: ListedGoal | None
    """
    How what it is a step of stands, ``None`` when nothing aims at it.
    """

    why_new: tuple[str, ...]
    """
    The sentences saying why this new idea is offered now, none for any other entry.
    """

    start_command: str | None
    """
    The command that starts it, ``None`` when none does.
    """

    page_url: str | None
    """
    The page showing it, ``None`` when none does.
    """

    first_step: str | None
    """
    What to do first, in one sentence, ``None`` when nothing says.
    """

    proposed_by: OrderStrategy
    """
    The strategy that proposed it, kept to compare strategies and not shown to the
    owner.
    """

    is_judged_by_plan: Annotated[bool, FALSE_LEFT_OUT] = False
    """
    Whether whom it helps is known only of its whole plan.
    """

    @property
    def work_name(self) -> str:
        """
        The name of its work in lower case.
        """
        return WorkReferenceText().caseless_name_of(reference=self.work)

    @property
    def standing(self) -> StandingEntry:
        """
        It, to be kept in a later list of the day.
        """
        return StandingEntry(
            work_name=self.work_name,
            proposed_by=self.proposed_by,
            listed_because=self.listed_because,
            placed_because=self.placed_because,
        )

    @classmethod
    def from_plan_entry(
        cls, *, entry: DayPlanEntry, place: int, outlook: GoalOutlook | None
    ) -> DailyListEntry:
        """
        :param entry: An entry of a day's list.
        :param place: Its place on the list, 1 for the first.
        :param outlook: How what it is a step of stands, ``None`` without any.
        :return: The entry as written.
        """
        task = entry.task
        return cls(
            order=place,
            work=task.work_reference,
            title=task.plain_title,
            task_kind=(TaskKind.ANSWER if entry.question else task.task_kind),
            focus_area_name=task.focus_area_name,
            points_by_area=task.points_by_area,
            is_area_judged=task.is_area_judged,
            kind=task.known_kind,
            effort=EntryEffort(
                size_bucket_name=(
                    None
                    if task.known_size_bucket is None
                    else task.known_size_bucket.name
                ),
                points=task.ledger_points if task.is_effort_known else None,
                unknown_size_text=task.unknown_size_text,
                minutes=task.minutes,
            ),
            reasons=tuple(
                EntryReason.from_contribution(contribution=contribution, task=task)
                for contribution in entry.contributions
            ),
            helps={
                beneficiary: size or UnjudgedBenefit.UNKNOWN
                for beneficiary, size in task.sizes_by_beneficiary.items()
            },
            actionable_because=entry.actionable_because,
            listed_because=entry.listed_because,
            placed_because=entry.placed_because,
            question=entry.question,
            state=task.state,
            goal=(
                None if outlook is None else ListedGoal.from_outlook(outlook=outlook)
            ),
            why_new=(
                () if entry.idea_case is None else tuple(entry.idea_case.sentences())
            ),
            start_command=entry.start.command,
            page_url=entry.start.url,
            first_step=entry.start.text,
            proposed_by=entry.proposed_by,
            is_judged_by_plan=task.is_judged_by_plan,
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
    How much work there is: what is ready, and what waits on someone else.

    Work that is deferred, handed over or waits on the owner's own work is in no
    ranking.
    """

    hidden: dict[LeftOutReason, int]
    """
    How much of :attr:`ready_or_waiting` is not on the list, by why.
    """

    entries: tuple[DailyListEntry, ...]
    """
    The entries, in the order to take them.
    """

    goals: tuple[ListedGoal, ...]
    """
    Everything the owner aims at, the earliest deadline first.
    """

    paces: tuple[ListedPace, ...]
    """
    How fast each area goes.
    """

    pace_of_all_areas: WeeklyPace | None
    """
    The points finished a week over all areas, ``None`` when too few weeks have finished
    work.
    """

    states: dict[WorkState, int]
    """
    How much of all open work, ready or not, is in each state.
    """

    states_by_area: tuple[AreaStates, ...]
    """
    The same for each area.
    """

    questions: tuple[ListedQuestion, ...]
    """
    What only the owner can answer, for their page to choose from.
    """

    ends_not_asked_count: int
    """
    How many more pieces have a likely end that is asked about once they come up.
    """

    plain_findings: tuple[PlainFinding, ...]
    """
    Those of :attr:`findings` the owner can act on, in the words of their page, the most
    urgent first.
    """

    account: ListAccount
    """
    Why the list is as it is.
    """

    @property
    def tasks(self) -> tuple[ListedTask, ...]:
        """
        What the owner is to do, without the work that is only asked about.
        """
        return tuple(
            ListedTask(
                work=entry.work,
                task_kind=entry.task_kind,
                points_by_area=entry.points_by_area,
            )
            for entry in self.entries
            if entry.question is None
        )

    @classmethod
    def from_day_plan(cls, *, plan: DayPlan, words: FindingWords) -> DailyList:
        """
        :param plan: A day's list.
        :param words: The words of the owner's page.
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
            hidden=plan.hidden_counts,
            entries=tuple(
                DailyListEntry.from_plan_entry(
                    entry=entry,
                    place=place,
                    outlook=plan.outlook_by_work_name.get(entry.task.work_name),
                )
                for place, entry in enumerate(plan.entries, start=1)
            ),
            goals=tuple(
                ListedGoal.from_outlook(outlook=outlook) for outlook in plan.outlooks
            ),
            paces=tuple(
                ListedPace(
                    focus_area_name=pace.focus_area_name,
                    planned=pace.planned_week,
                    finished=pace.measured_week,
                )
                for pace in plan.paces
            ),
            pace_of_all_areas=plan.pace_of_all_areas,
            states=plan.open_work.count_by_state,
            states_by_area=tuple(
                AreaStates(focus_area_name=area_name, states=states)
                for area_name, states in plan.open_work.count_by_area.items()
            ),
            questions=tuple(
                ListedQuestion.from_question(question=question)
                for question in plan.questions
            ),
            ends_not_asked_count=plan.ends_not_asked_count,
            plain_findings=words.in_order_of_urgency(findings=plan.findings),
            account=plan.account,
        )

    @classmethod
    def read_from(cls, *, file: Path) -> DailyList:
        """
        :param file: A file :meth:`write_to` wrote.
        :raises pydantic.ValidationError: If it holds something else.
        :return: The list it holds.
        """
        return cls.from_json(data=json.loads(TextFile(path=file).read()))

    def write_to(self, *, file: Path) -> None:
        """
        :param file: The file to write whole, which then holds private judgements.
        """
        text = json.dumps(self.to_json(), indent=2, ensure_ascii=False)
        TextFile(path=file).write_whole(text=f"{text}\n")

    def keeping(self, *, standing: tuple[DailyListEntry, ...]) -> DailyList:
        """
        :param standing: The entries of an earlier list of the day.
        :return: The list, saying of each entry they have what they say of it.
        """
        earlier = {entry.work_name: entry for entry in standing}
        return replace(
            self,
            entries=tuple(
                replace(earlier.get(entry.work_name, entry), order=entry.order)
                for entry in self.entries
            ),
        )
