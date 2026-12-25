"""
One day's short list: open work put in order inside the weekly shares, with one question
about work whose benefit nobody knows, and what the list leaves out.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum

from krrood.exceptions import DataclassException

from basstler.github.repository import IssueReference
from basstler.recommender.assessed_task import AssessedTask, OwnerKnowledge
from basstler.recommender.benefit_order import BenefitOrder, FeatureContribution
from basstler.recommender.exceptions import (
    DatedWorkNotListed,
    DeadlinePassed,
    LeastShareOutOfReach,
    NoWorkLogged,
    OnlyCappedAreasReady,
    ProblemsNotDescribed,
    RankingOutdated,
    TaskExceedsMostShare,
    UnknownPrivateFiles,
    WorkWithoutFocusArea,
)
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.private_inputs import SetAsideReason
from basstler.recommender.weekly_ledger import WeeklyLedger, WeeklyRhythm
from basstler.recommender.work_order import OrderStrategy, PlacingReason, WorkOrder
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

    HELPS_NOBODY = "it is judged to help nobody"
    """
    Work whose every judgement says that it does not help.
    """

    RANKED_LOWER = "the day is full with work that comes first"
    """
    Work that may be listed on another day.
    """


class ListingReason(StrEnum):
    """
    Why the list took an entry when it did.
    """

    NEAR_DEADLINE = "its deadline is the nearest"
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

    placed_because: PlacingReason
    """
    What put it before the next task the list could have taken, by the order that
    proposed it.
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
    How much of that work is not listed, by why.
    """

    @property
    def ready_or_waiting_count(self) -> int:
        """
        How much of the work the list was made from is ready, or waits on someone else.

        .. note:: Open work that is deferred, handed over or waits on the owner's own work
            is in no published ranking, so it is not counted.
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

    benefit_order: BenefitOrder
    """
    The order explaining every entry, which says what deadline is near.
    """

    unlisted: list[AssessedTask]
    """
    The tasks known to be useful not listed yet.
    """

    logged_points: int
    """
    What was done already on the day.
    """

    entries: list[DayPlanEntry] = field(default_factory=list)
    """
    What is listed so far.
    """

    @property
    def day_points(self) -> int:
        """
        What the day's logged work and the listed tasks add up to.
        """
        return self.logged_points + sum(
            entry.task.ledger_points for entry in self.entries
        )

    @property
    def day_budget(self) -> int:
        """
        The most points :attr:`day_points` reaches, unless one task alone counts more.
        """
        return self.ledger.policy.daily_queue.maximum_point_budget_for_the_day

    def unlisted_reason_of(self, *, task: AssessedTask) -> HiddenReason:
        """
        :param task: One of :attr:`unlisted`.
        :return: Why it is not on the list.
        """
        if self.fits_week(task=task):
            return HiddenReason.RANKED_LOWER
        return HiddenReason.AREA_AT_MOST_SHARE

    def fits_day(self, *, task: AssessedTask) -> bool:
        """
        :param task: A task not listed.
        :return: Whether it fits the points left; the first work of the day always does.
        """
        if not self.entries and self.logged_points == 0:
            return True
        return self.day_points + task.ledger_points <= self.day_budget

    def fits_week(self, *, task: AssessedTask) -> bool:
        """
        :param task: A task not listed.
        :return: Whether its area has room for it this week.
        """
        return self.ledger.has_room_for(
            area_name=task.focus_area_name, points=task.ledger_points
        )

    def add_next(self, *, order: WorkOrder) -> bool:
        """
        List the first task of *order* among those of the nearest deadline, else of the
        area the week needs served, else of all.

        :param order: The order proposing the task.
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
        task, *others = order.arrange(tasks=candidates)
        self.unlisted.remove(task)
        self.entries.append(
            DayPlanEntry(
                task=task,
                proposed_by=order.strategy,
                listed_because=listed_because,
                placed_because=order.placing_reason_of(task=task, others=others),
                contributions=self.benefit_order.explain(task=task),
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
        if due_first := self.benefit_order.nearest_due(tasks=fitting):
            return ListingReason.NEAR_DEADLINE, due_first
        area_names = tuple(
            dict.fromkeys(
                task.focus_area_name
                for task in fitting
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
                    task for task in fitting if task.focus_area_name == area_name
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
        self,
        *,
        tasks: Iterable[WorkTask],
        waiting: Iterable[WaitingWork] = (),
        built_on: date | None = None,
    ) -> DayPlan:
        """
        :param tasks: What the owner can do now.
        :param waiting: The work that waits on someone else.
        :param built_on: The day *tasks* and *waiting* were found, ``None`` for the day
            being planned.
        :raises UndeclaredFocusArea: If a private input names an area the policy lacks.
        :raises CorrectionNamesNoSizeBucket: If one names a size bucket it lacks.
        :return: The day's list.
        """
        self.knowledge.refuse_names_undeclared_in(policy=self.policy)
        assessed = self.knowledge.assess(tasks=tasks, policy=self.policy, day=self.day)
        listable = [task for task in assessed if not task.is_never_listed]
        draft = self._filled_draft(listable=listable)
        questions = self._questions_about(listable=listable, draft=draft)
        asked = {entry.task.work_reference for entry in questions}
        unlisted_reasons = [
            *((task, draft.unlisted_reason_of(task=task)) for task in draft.unlisted),
            *(
                (task, HiddenReason.BENEFIT_UNKNOWN)
                for task in listable
                if not task.is_benefit_known and task.work_reference not in asked
            ),
        ]
        hidden_reasons = [
            *(work.reason for work in waiting),
            *(
                HiddenReason.TRACKS_PLAN if task.tracks_plan else task.set_aside_reason
                for task in assessed
                if task.is_never_listed
            ),
            *(HiddenReason.HELPS_NOBODY for task in listable if task.helps_nobody),
            *(reason for _, reason in unlisted_reasons),
        ]
        return DayPlan(
            day=self.day,
            entries=(*draft.entries, *questions),
            findings=(
                *self._passed_deadlines(listable=listable),
                *(
                    DatedWorkNotListed(
                        title=task.title,
                        deadline=task.correction.deadline,
                        day=self.day,
                        reason=reason,
                    )
                    for task, reason in unlisted_reasons
                    if self.benefit_order.is_due_soon(task=task)
                ),
                *self._week_findings(draft=draft, listable=listable),
                *self._input_findings(
                    assessed=assessed, listable=listable, built_on=built_on
                ),
            ),
            hidden_counts=dict(Counter(hidden_reasons)),
        )

    def _filled_draft(self, *, listable: list[AssessedTask]) -> DayPlanDraft:
        """
        :param listable: Every task that may be listed.
        :return: The day's list, filled with those known to be useful.
        """
        ledger = WeeklyLedger(
            policy=self.policy,
            day=self.day,
            work_done=self.knowledge.work_log.work_done,
            rhythm=self.rhythm,
        )
        draft = DayPlanDraft(
            ledger=ledger,
            benefit_order=self.benefit_order,
            unlisted=[task for task in listable if task.is_known_useful],
            logged_points=ledger.points_by_area(
                first_day=self.day, last_day=self.day
            ).total(),
        )
        for position in range(self.most_tasks_a_day):
            if not draft.add_next(order=self.orders[position % len(self.orders)]):
                break
        return draft

    def _questions_about(
        self, *, listable: list[AssessedTask], draft: DayPlanDraft
    ) -> tuple[DayPlanEntry, ...]:
        """
        :param listable: Every task that may be listed.
        :param draft: The filled list.
        :return: The one question of the day, about a task of unknown benefit in an area
            below its most share: of the nearest deadline, else of the area whose least
            share is furthest out of reach, else of any; none without such a task.
        """
        askable = [
            task
            for task in listable
            if not task.is_benefit_known
            and draft.ledger.has_room_for(area_name=task.focus_area_name, points=0)
        ]
        tasks_out_of_reach = (
            [
                task
                for task in askable
                if task.focus_area_name == finding.focus_area_name
            ]
            for finding in self._shares_out_of_reach(draft=draft, listable=listable)
        )
        candidates = self.benefit_order.nearest_due(tasks=askable) or next(
            filter(None, tasks_out_of_reach), askable
        )
        if not candidates:
            return ()
        task, *others = self.benefit_order.arrange(tasks=candidates)
        return (
            DayPlanEntry(
                task=task,
                proposed_by=self.benefit_order.strategy,
                listed_because=ListingReason.FIND_OUT,
                placed_because=self.benefit_order.placing_reason_of(
                    task=task, others=others
                ),
                contributions=self.benefit_order.explain(task=task),
                question=FindOutQuestion.about(task=task),
            ),
        )

    def _shares_out_of_reach(
        self, *, draft: DayPlanDraft, listable: list[AssessedTask]
    ) -> tuple[LeastShareOutOfReach, ...]:
        """
        :param draft: The filled list.
        :param listable: Every task that may be listed.
        :return: A finding for each area behind its least share that nothing known to be
            useful is ready for, the furthest behind first.
        """
        served = {task.focus_area_name for task in listable if task.is_known_useful}
        findings = (
            LeastShareOutOfReach(
                focus_area_name=target.focus_area_name,
                missing_points=missing_points,
                unjudged_task_count=sum(
                    task.focus_area_name == target.focus_area_name
                    and not task.is_benefit_known
                    for task in listable
                ),
            )
            for target in self.policy.weekly_targets
            if target.focus_area_name not in served
            and (
                missing_points := draft.ledger.points_missing_for(
                    area_name=target.focus_area_name
                )
            )
            > 0
        )
        return tuple(
            sorted(findings, key=lambda finding: finding.missing_points, reverse=True)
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

    def _week_findings(
        self, *, draft: DayPlanDraft, listable: list[AssessedTask]
    ) -> Iterator[DataclassException]:
        """
        :param draft: The filled list.
        :param listable: Every task that may be listed.
        :return: What keeps the week from holding its shares: full areas, a last week
            below its plan, an empty work log, then least shares out of reach.
        """
        yield from self._capped_findings(draft=draft)
        shortfall = draft.ledger.last_week_shortfall
        if shortfall is not None:
            yield shortfall
        log = self.knowledge.work_log
        if self.policy.focus_areas and log.holds_nothing_until(day=self.day):
            yield NoWorkLogged(file_name=log.file_name)
        yield from self._shares_out_of_reach(draft=draft, listable=listable)

    def _input_findings(
        self,
        *,
        assessed: tuple[AssessedTask, ...],
        listable: list[AssessedTask],
        built_on: date | None,
    ) -> Iterator[DataclassException]:
        """
        :param assessed: Every task there is.
        :param listable: Those that may be listed.
        :param built_on: The day the tasks were found, ``None`` for the day planned.
        :return: What is wrong with the inputs: names of nothing ready, work of no area,
            problems nothing describes, unknown files, then an old ranking.
        """
        yield from self.knowledge.findings_about_work_not_ready(
            tasks=assessed, day=self.day
        )
        without_area_count = sum(task.focus_area_name is None for task in listable)
        if without_area_count and self.policy.focus_areas:
            yield WorkWithoutFocusArea(task_count=without_area_count)
        if missing_ids := self.knowledge.missing_problem_ids:
            yield ProblemsNotDescribed(problem_ids=missing_ids)
        if unknown_file_names := self.knowledge.unknown_file_names:
            yield UnknownPrivateFiles(
                file_names=unknown_file_names,
                known_file_names=tuple(file.name for file in PrivateInputFile),
            )
        if (
            built_on is not None
            and (self.day - built_on).days > self.rhythm.most_days_between_lists
        ):
            yield RankingOutdated(built_on=built_on, day=self.day)
