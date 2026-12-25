"""
One day's short list: open work put in order inside the weekly shares, with one question
about work whose benefit nobody knows, and what the list leaves out.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum

from krrood.exceptions import DataclassException

from basstler.github.repository import IssueReference
from basstler.recommender.assessed_task import AssessedTask, OwnerKnowledge
from basstler.recommender.benefit_order import BenefitOrder, FeatureContribution
from basstler.recommender.exceptions import (
    DeadlinePassed,
    OnlyCappedAreasReady,
    ProblemsNotDescribed,
    TaskExceedsMostShare,
    WorkWithoutFocusArea,
)
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.private_inputs import SetAsideReason
from basstler.recommender.weekly_ledger import WeeklyLedger, WeeklyRhythm
from basstler.recommender.work_order import OrderStrategy, WorkOrder
from basstler.recommender.work_task import WaitingReason, WaitingWork, WorkTask

# %% what the list says of itself


class HiddenReason(StrEnum):
    """
    Why work that is neither set aside nor waiting is not on the day's list.
    """

    TRACKS_PLAN = "it is where changes to a plan are announced"
    """
    An issue a plan is tracked in, which is no work.
    """

    BENEFIT_UNKNOWN = "nobody judged whom it helps"
    """
    Work that is asked about, one a day, rather than ordered.
    """

    AREA_AT_MOST_SHARE = "its area has no room for it this week"
    """
    Work that would take its area past its most share of the week.
    """

    RANKED_LOWER = "other work comes first today"
    """
    Work that may be listed on another day.
    """


class ListingReason(StrEnum):
    """
    Why the list took an entry when it did.
    """

    AREA_WAITED_LONGEST = "its area waited too long"
    AREA_BEHIND_LEAST_SHARE = "its area is furthest behind its least share"
    RANK = "it ranks first"
    FIND_OUT = "nobody knows whom it helps"


class FindOutQuestion(StrEnum):
    """
    The cheapest question that settles whether work of unknown benefit is worth doing,
    by what is known of the work.
    """

    STARTED = (
        "Its pull request is already open: who would miss it if you closed it today?"
    )
    ISSUE = "When did this last cost you time, and how much?"
    PLANNED = "What could you not do last month because this is missing?"

    @classmethod
    def about(cls, *, task: AssessedTask) -> FindOutQuestion:
        """
        :param task: A task of unknown benefit.
        :return: The question to ask about it.
        """
        if not task.starts_new_work:
            return cls.STARTED
        if isinstance(task.work_reference, IssueReference):
            return cls.ISSUE
        return cls.PLANNED


@dataclass(frozen=True, kw_only=True)
class DayPlanEntry:
    """
    One task on the day's list.
    """

    task: AssessedTask
    """
    The task.
    """

    proposed_by: OrderStrategy
    """
    The strategy of the order that proposed it.
    """

    listed_because: ListingReason
    """
    Why the list took it.
    """

    contributions: tuple[FeatureContribution, ...]
    """
    What moves it in the benefit order, furthest first, whichever order proposed it.
    """

    question: FindOutQuestion | None = None
    """
    What to find out, ``None`` for an entry to work on.
    """


@dataclass(frozen=True, kw_only=True)
class DayPlan:
    """
    One day's list.
    """

    day: date
    """
    The day it is for.
    """

    entries: tuple[DayPlanEntry, ...]
    """
    The day's entries in the order to take them, the question last.
    """

    findings: tuple[DataclassException, ...]
    """
    What the owner has to know or fix, passed deadlines leading.
    """

    hidden_counts: dict[SetAsideReason | WaitingReason | HiddenReason, int]
    """
    How much open work is not listed, by why.
    """

    @property
    def total(self) -> int:
        """
        How much open work there is, listed or not.
        """
        return len(self.entries) + sum(self.hidden_counts.values())


# %% filling the day


@dataclass(kw_only=True)
class DayPlanDraft:
    """
    A day's list while it is filled.
    """

    ledger: WeeklyLedger
    """
    The week's work, what the draft already holds included.
    """

    unlisted: list[AssessedTask]
    """
    The tasks of known benefit not listed yet.
    """

    entries: list[DayPlanEntry] = field(default_factory=list)
    """
    What is listed so far.
    """

    @property
    def day_points(self) -> int:
        """
        What the listed tasks add up to.
        """
        return sum(entry.task.ledger_points for entry in self.entries)

    @property
    def day_budget(self) -> int:
        """
        The most points the listed tasks add up to, unless one task alone counts more.
        """
        return self.ledger.policy.daily_queue.maximum_point_budget_for_the_day

    @property
    def unlisted_reasons(self) -> list[HiddenReason]:
        """
        Why each of :attr:`unlisted` is not on the list.
        """
        return [
            HiddenReason.RANKED_LOWER
            if self.fits_week(task=task)
            else HiddenReason.AREA_AT_MOST_SHARE
            for task in self.unlisted
        ]

    def fits_day(self, *, task: AssessedTask) -> bool:
        """
        :param task: A task not listed.
        :return: Whether it fits the points left; the day's first task always does.
        """
        return (
            not self.entries or self.day_points + task.ledger_points <= self.day_budget
        )

    def fits_week(self, *, task: AssessedTask) -> bool:
        """
        :param task: A task not listed.
        :return: Whether its area has room for it this week.
        """
        return self.ledger.has_room_for(
            area_name=task.focus_area_name, points=task.ledger_points
        )

    def add_next(self, *, order: WorkOrder, explaining_order: BenefitOrder) -> bool:
        """
        List the first task of *order* from the area the week needs served, or from any
        area when the week needs none.

        :param order: The order proposing the task.
        :param explaining_order: The benefit order, which explains it.
        :return: Whether any task was left that fits.
        """
        fitting = [
            task
            for task in self.unlisted
            if self.fits_day(task=task) and self.fits_week(task=task)
        ]
        if not fitting:
            return False
        listed_because, candidates = self._candidates_among(fitting=fitting)
        task = order.arrange(tasks=candidates)[0]
        self.unlisted.remove(task)
        self.entries.append(
            DayPlanEntry(
                task=task,
                proposed_by=order.strategy,
                listed_because=listed_because,
                contributions=explaining_order.explain(task=task),
            )
        )
        self.ledger = self.ledger.with_planned(
            area_name=task.focus_area_name, points=task.ledger_points
        )
        return True

    def _candidates_among(
        self, *, fitting: list[AssessedTask]
    ) -> tuple[ListingReason, list[AssessedTask]]:
        """
        :param fitting: The tasks that fit the day and the week.
        :return: Those the next entry comes from, and why from them.
        """
        useful = [task for task in fitting if task.is_known_useful]
        area_names = tuple(
            dict.fromkeys(
                task.focus_area_name
                for task in useful
                if task.focus_area_name is not None
            )
        )
        needed_areas = {
            ListingReason.AREA_WAITED_LONGEST: self.ledger.area_waiting_too_long(
                area_names=area_names
            ),
            ListingReason.AREA_BEHIND_LEAST_SHARE: self.ledger.area_furthest_behind(
                area_names=area_names
            ),
        }
        for listing_reason, area_name in needed_areas.items():
            if area_name is not None:
                return listing_reason, [
                    task for task in useful if task.focus_area_name == area_name
                ]
        return ListingReason.RANK, fitting


@dataclass(frozen=True, kw_only=True)
class DayPlanner:
    """
    Makes a day's list from everything the owner could do.
    """

    policy: PriorityPolicy
    """
    The policy with the day's budget and the weekly targets.
    """

    knowledge: OwnerKnowledge
    """
    What the owner's private inputs say.
    """

    benefit_order: BenefitOrder
    """
    The order explaining every entry and choosing the question.
    """

    orders: tuple[WorkOrder, ...]
    """
    The orders proposing the entries, which take turns.
    """

    most_tasks_a_day: int = 5
    """
    The most tasks to work on the list holds, the question not counted.
    """

    rhythm: WeeklyRhythm = WeeklyRhythm()
    """
    How the owner's weeks run.
    """

    @property
    def day(self) -> date:
        """
        The day being planned.
        """
        return self.benefit_order.day

    def plan(
        self, *, tasks: Iterable[WorkTask], waiting: Iterable[WaitingWork] = ()
    ) -> DayPlan:
        """
        :param tasks: What the owner can do now.
        :param waiting: The work that waits on someone else.
        :raises UndeclaredFocusArea: If a private input names an area the policy lacks.
        :raises CorrectionNamesNoSizeBucket: If one names a size bucket it lacks.
        :return: The day's list.
        """
        self.knowledge.refuse_names_undeclared_in(policy=self.policy)
        assessed = self.knowledge.assess(tasks=tasks, policy=self.policy, day=self.day)
        listable = [task for task in assessed if not task.is_never_listed]
        draft = self._filled_draft(listable=listable)
        questions = self._questions_about(listable=listable, draft=draft)
        hidden_counts = Counter(work.reason for work in waiting)
        hidden_counts.update(
            HiddenReason.TRACKS_PLAN if task.tracks_plan else task.set_aside_reason
            for task in assessed
            if task.is_never_listed
        )
        hidden_counts.update(draft.unlisted_reasons)
        unjudged_count = sum(not task.is_benefit_known for task in listable)
        if unjudged_count > len(questions):
            hidden_counts[HiddenReason.BENEFIT_UNKNOWN] = unjudged_count - len(
                questions
            )
        shortfall = draft.ledger.last_week_shortfall
        return DayPlan(
            day=self.day,
            entries=(*draft.entries, *questions),
            findings=(
                *self._passed_deadlines(listable=listable),
                *self._capped_findings(draft=draft),
                *((shortfall,) if shortfall is not None else ()),
                *self._missing_input_findings(listable=listable),
            ),
            hidden_counts=dict(hidden_counts),
        )

    def _filled_draft(self, *, listable: list[AssessedTask]) -> DayPlanDraft:
        """
        :param listable: Every task that may be listed.
        :return: The day's list, filled with those of known benefit.
        """
        draft = DayPlanDraft(
            ledger=WeeklyLedger(
                policy=self.policy,
                day=self.day,
                work_done=self.knowledge.work_log.work_done,
                rhythm=self.rhythm,
            ),
            unlisted=[task for task in listable if task.is_benefit_known],
        )
        for position in range(self.most_tasks_a_day):
            order = self.orders[position % len(self.orders)]
            if not draft.add_next(order=order, explaining_order=self.benefit_order):
                break
        return draft

    def _questions_about(
        self, *, listable: list[AssessedTask], draft: DayPlanDraft
    ) -> tuple[DayPlanEntry, ...]:
        """
        :param listable: Every task that may be listed.
        :param draft: The filled list.
        :return: The one question of the day, about the task of unknown benefit that
            everything else known puts first, in an area below its most share; none
            without such a task.
        """
        askable = [
            task
            for task in listable
            if not task.is_benefit_known
            and draft.ledger.has_room_for(area_name=task.focus_area_name, points=0)
        ]
        return tuple(
            DayPlanEntry(
                task=task,
                proposed_by=self.benefit_order.strategy,
                listed_because=ListingReason.FIND_OUT,
                contributions=self.benefit_order.explain(task=task),
                question=FindOutQuestion.about(task=task),
            )
            for task in self.benefit_order.arrange(tasks=askable)[:1]
        )

    def _passed_deadlines(
        self, *, listable: list[AssessedTask]
    ) -> tuple[DeadlinePassed, ...]:
        """
        :param listable: Every task that may be listed.
        :return: A finding for each past its deadline, the longest past first.
        """
        passed = [
            DeadlinePassed(
                title=task.title, deadline=task.correction.deadline, day=self.day
            )
            for task in listable
            if task.correction.deadline is not None
            and task.correction.deadline < self.day
        ]
        return tuple(sorted(passed, key=lambda finding: finding.deadline))

    def _capped_findings(
        self, *, draft: DayPlanDraft
    ) -> tuple[OnlyCappedAreasReady | TaskExceedsMostShare, ...]:
        """
        :param draft: The filled list.
        :return: A finding when only capped areas have work left for a day that is not
            full, then one for each task its area never has room for.
        """
        never_fitting = tuple(
            TaskExceedsMostShare(
                title=task.title, points=task.ledger_points, most_points=most_points
            )
            for task in draft.unlisted
            if (
                most_points := draft.ledger.most_points_of(
                    area_name=task.focus_area_name
                )
            )
            is not None
            and task.ledger_points > most_points
        )
        if (
            len(draft.entries) >= self.most_tasks_a_day
            or draft.day_points >= draft.day_budget
            or not draft.unlisted
            or any(draft.fits_week(task=task) for task in draft.unlisted)
        ):
            return never_fitting
        return (
            OnlyCappedAreasReady(
                focus_area_names=tuple(
                    dict.fromkeys(task.focus_area_name for task in draft.unlisted)
                )
            ),
            *never_fitting,
        )

    def _missing_input_findings(
        self, *, listable: list[AssessedTask]
    ) -> tuple[WorkWithoutFocusArea | ProblemsNotDescribed, ...]:
        """
        :param listable: Every task that may be listed.
        :return: A finding for the work of no area, then one for problems judgements
            name that nothing describes.
        """
        without_area_count = sum(task.focus_area_name is None for task in listable)
        missing_ids = self.knowledge.missing_problem_ids
        return (
            *(
                (WorkWithoutFocusArea(task_count=without_area_count),)
                if without_area_count and self.policy.focus_areas
                else ()
            ),
            *((ProblemsNotDescribed(problem_ids=missing_ids),) if missing_ids else ()),
        )
