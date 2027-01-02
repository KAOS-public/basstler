"""
One day's short list: open work put in order inside the weekly shares, with one question
about work whose benefit nobody knows, and what the list leaves out.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from enum import StrEnum
from functools import cached_property

from krrood.exceptions import DataclassException

from basstler.github.repository import IssueReference
from basstler.json_model import ValidatedJSONModel
from basstler.recommender.absence import AbsenceReason
from basstler.recommender.area_scope import AreaScope
from basstler.recommender.assessed_task import AssessedTask, OwnerKnowledge
from basstler.recommender.benefit_order import BenefitOrder, FeatureContribution
from basstler.recommender.exceptions import (
    DatedWorkNotListed,
    DeadlinePassed,
    IdeasFillDay,
    LeastShareNotServed,
    LeastShareOutOfReach,
    NoWorkLogged,
    OnlyCappedAreasReady,
    ProblemsNotDescribed,
    RankingOutdated,
    TaskExceedsMostShare,
    UnknownPrivateFiles,
    WorkLoggedLater,
    WorkLogOutdated,
    WorkWithoutFocusArea,
)
from basstler.recommender.extra_work import ExtraWork, ExtraWorkTask
from basstler.recommender.goal_outlook import AreaPace, GoalOutlook, GoalReview
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.new_ideas import (
    IdeaAdmission,
    NewIdeaAllowance,
    NewIdeaCase,
)
from basstler.recommender.open_work import OpenWork
from basstler.recommender.owner_questions import OwnerQuestion, OwnerQuestions
from basstler.recommender.owner_settings import NewWorkRule
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.private_inputs import (
    HasWorkReference,
    SetAsideReason,
    WorkStep,
)
from basstler.recommender.weekly_pace import WeeklyPace
from basstler.recommender.weekly_ledger import WeeklyLedger, WeeklyRhythm
from basstler.recommender.work_order import OrderStrategy, PlacingReason, WorkOrder
from basstler.recommender.work_state import WorkState
from basstler.recommender.work_task import (
    RepositoryTask,
    TaskKind,
    WaitingReason,
    WaitingWork,
    WorkStart,
    WorkTask,
)

# %% what the list says of itself


class HiddenReason(StrEnum):
    """
    Why work that is neither set aside nor waiting is not on the day's list.
    """

    TRACKS_PLAN = "it is where changes to a plan are announced"
    """
    An issue a plan is tracked in, which is no work.
    """

    BENEFIT_UNKNOWN = "nobody knows whom it helps"
    """
    Work that is asked about, one a day, rather than ordered.
    """

    AREA_AT_MOST_SHARE = "its area has no room for it this week"
    """
    Work that would take its area past its most share of the week.
    """

    HELPS_NOBODY = "it is judged to help nobody"
    """
    Work judged not to help any beneficiary.
    """

    IDEA_KEPT = "it is an idea, kept until something is brought to an end"
    """
    Work nobody began and nothing aims at, which the owner's rule keeps for now.
    """

    RESTS = "it was shown on three days without an answer, and rests for a week"
    """
    Work that gives its place to the next of its kind for a while.
    """

    RANKED_LOWER = "the day is full with work that comes first"
    """
    Work that may be listed on another day.
    """


class ListingReason(StrEnum):
    """
    Why the list took an entry when it did.
    """

    PRIORITY_ISSUE = "an issue that waits for you goes first"
    NEAR_DEADLINE = "its deadline is near"
    FREES_DATED_WORK = "frees work with a near deadline"
    AREA_WAITED_LONGEST = "its area waited too long"
    AREA_BEHIND_LEAST_SHARE = "its area is furthest behind"
    GOAL_STEP = "it is the next step of what you aim at"
    NEXT_GOAL = "one place a day keeps the goal after it moving"
    HALF_FINISHED = "it brings something begun closer to its end"
    ABOUT_EXISTING_WORK = "it is a decision or a review about work that exists already"
    REVIEW_BEGUN = "you began a review of it and never sent it"
    IDEA_ADMITTED = "something was brought to an end, which makes room for a new idea"
    IDEAS_ONLY = "nothing you aim at and nothing you began can be done today"
    RANK = "it ranks first"
    FIND_OUT = "nobody knows whom it helps"
    NOTHING_ELSE = "nothing else that helps fits what is left of the day"

    @property
    def is_about_deadline(self) -> bool:
        """
        Whether a near deadline put the entry there.
        """
        return self in (ListingReason.NEAR_DEADLINE, ListingReason.FREES_DATED_WORK)


class ShareShortfallReason(StrEnum):
    """
    Why the list leaves out work, or gives an area less than its least share needs.
    """

    PUT_OFF = "put off by you"
    PRIORITY_ISSUES_FIRST = "issues waiting for you came first"
    DATED_WORK_FIRST = "work with a near deadline came first"
    OTHER_AREA_FIRST = "other areas came first"
    DAY_FULL = "no room left today"
    NO_ROOM_LEFT = "too large for what is left today"
    SHARE_USED_UP = "its share is used up"
    AREA_AT_MOST_SHARE = "too large for this week"
    ONLY_IDEAS_LEFT = "your rule keeps new ideas back"
    RESTS = "rests a week after three days unanswered"
    LIST_FULL = "the list was full"
    EARLIER_GOAL_FIRST = "the earlier goal comes first"

    @property
    def holds_in_every_order(self) -> bool:
        """
        Whether the work stays off the list wherever the others rank.
        """
        return self in (
            self.PUT_OFF,
            self.SHARE_USED_UP,
            self.AREA_AT_MOST_SHARE,
            self.ONLY_IDEAS_LEFT,
            self.RESTS,
        )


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


type LeftOutReason = SetAsideReason | WaitingReason | AbsenceReason | HiddenReason
"""
Why open work is not on the day's list.
"""


class AreaAccount(ValidatedJSONModel):
    """
    What one area has of its week, and what the list gave it.
    """

    focus_area_name: str
    """
    The area.
    """

    least_points: float
    """
    The points of its least share of the week, 0 without one.
    """

    most_points: float | None
    """
    Those of its most share, ``None`` without one.
    """

    counted_points: float
    """
    The points done for it this week, before the list.
    """

    listed_count: int
    """
    How many tasks the list gave it, questions left out.
    """

    shortfall_reason: ShareShortfallReason | None
    """
    What kept its next useful task off the list, ``None`` when it has no other.
    """


class LeftOutWork(HasWorkReference):
    """
    One piece of work that the list left out.
    """

    reason: ShareShortfallReason
    """
    What kept it off.
    """


class ListAccount(ValidatedJSONModel):
    """
    What a day's list gave each area, and what it left out first.
    """

    done_points: float
    """
    What was done on the day already, which takes up room of the day too.
    """

    listed_points: float
    """
    What the listed tasks take of it.
    """

    areas: tuple[AreaAccount, ...]
    """
    Each area, as the policy lists them.
    """

    left_out: tuple[LeftOutWork, ...]
    """
    Some work that is not listed: what the owner put off, then what helps most.
    """

    priority_issue_count: int | None
    """
    How many listed issues go before all other work, ``None`` when no account's do.
    """

    unread_repository_count: int
    """
    How many repositories the last look could not read.
    """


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

    idea_case: NewIdeaCase | None = None
    """
    What speaks for it where it is a new idea, ``None`` for any other entry.
    """

    @property
    def start(self) -> WorkStart:
        """
        How the owner begins: a question by looking at the work and answering, never by
        the work itself.
        """
        if self.question is None:
            return self.task.start
        return WorkStart(
            url=self.task.start.url,
            text="Look at it for two minutes, then answer here in one sentence.",
        )

    @property
    def actionable_because(self) -> str:
        """
        Why it can be done now: a question because nobody knows its answer.
        """
        if self.question is None:
            return self.task.actionable_because
        return self.listed_because


@dataclass(frozen=True, kw_only=True)
class StandingEntry:
    """
    An entry of an earlier list of the same day, which keeps its place while its work
    may still be listed.
    """

    work_name: str
    """
    The name of its work in lower case.
    """

    proposed_by: OrderStrategy
    """
    The strategy of the order that proposed it.
    """

    listed_because: ListingReason
    """
    Why that list took it.
    """

    placed_because: PlacingReason
    """
    What put it before the next task that list could have taken.
    """

    @classmethod
    def of_entry(cls, *, entry: DayPlanEntry) -> StandingEntry:
        """
        :param entry: An entry of a day's list.
        :return: It, to be kept in a later list of the day.
        """
        return cls(
            work_name=entry.task.work_name,
            proposed_by=entry.proposed_by,
            listed_because=entry.listed_because,
            placed_because=entry.placed_because,
        )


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

    hidden_counts: dict[LeftOutReason, int]
    """
    How much of that work is not listed, by why.
    """

    outlooks: tuple[GoalOutlook, ...]
    """
    How everything the owner aims at stands, the earliest deadline first.
    """

    paces: tuple[AreaPace, ...]
    """
    How fast each area goes, as planned and as it really was.
    """

    pace_of_all_areas: WeeklyPace | None
    """
    The points finished a week over all areas, ``None`` when too few weeks have finished
    work.
    """

    open_work: OpenWork
    """
    All the open work, on the list or not.
    """

    questions: tuple[OwnerQuestion, ...]
    """
    What only the owner can answer about the work, for their page to choose from.
    """

    ends_not_asked_count: int
    """
    How many more pieces have a likely end nobody is asked about, since the answer
    changes neither this list nor the next.
    """

    outlook_by_work_name: dict[str, GoalOutlook]
    """
    For each piece of work aimed at, how the aim with the least slack stands.
    """

    account: ListAccount
    """
    Why the list is as it is.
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

REASON_BY_WANTED_STATE = {
    WorkState.AIMED: ListingReason.GOAL_STEP,
    WorkState.HALF_FINISHED: ListingReason.HALF_FINISHED,
}
"""
The states every day holds one task of where any can be done, what aims first, and why
the list takes it.
"""


@dataclass(frozen=True, kw_only=True)
class ListingChoice:
    """
    The tasks the next entry comes from.
    """

    listed_because: ListingReason
    """
    Why from them.
    """

    tasks: list[AssessedTask]
    """
    The tasks, at least one.
    """

    are_goal_steps: bool = False
    """
    Whether the time left for the aims orders them, rather than an order of work.
    """


@dataclass(frozen=True, kw_only=True)
class AreaGoals:
    """
    The goals of one area on a day. While the first has work left, the later ones share
    one place, except that their steps due soon always come in.
    """

    first: GoalOutlook
    """
    The one in most need of those with work left on the day.
    """

    later: tuple[GoalOutlook, ...]
    """
    The ones after it, the one in most need leading.
    """

    names_worked_on: frozenset[str]
    """
    The work the owner did something for on the day.
    """

    last_start: date
    """
    Until when the last day to start a goal is soon.
    """

    @cached_property
    def starting_soon(self) -> tuple[GoalOutlook, ...]:
        """
        Those of :attr:`later` that have to start soon.
        """
        return tuple(
            outlook
            for outlook in self.later
            if outlook.start_by is not None and outlook.start_by <= self.last_start
        )

    @cached_property
    def later_step_names(self) -> frozenset[str]:
        """
        The steps of :attr:`later` that are none of :attr:`first`.
        """
        return self._steps_of(outlooks=self.later).difference(self.first.aim.step_names)

    def is_place_taken_by(self, *, entries: list[DayPlanEntry]) -> bool:
        """
        :param entries: What is listed.
        :return: Whether the later goals have their place: by a step of their own listed
            or done on the day, or by one shared with :attr:`first` that got it.
        """
        given_names = {
            entry.task.work_name
            for entry in entries
            if entry.listed_because is ListingReason.NEXT_GOAL
        }
        own_names = self.later_step_names
        return not (
            own_names.isdisjoint(self._names_moved_by(entries=entries))
            and given_names.isdisjoint(self._steps_of(outlooks=self.later))
        )

    def is_one_moved_by(self, *, entries: list[DayPlanEntry]) -> bool:
        """
        :param entries: What is listed.
        :return: Whether the day keeps a later goal moving: the place is taken, or a
            step shared with :attr:`first` moves one that starts soon.
        """
        return self.is_place_taken_by(entries=entries) or not self._steps_of(
            outlooks=self.starting_soon
        ).isdisjoint(self._names_moved_by(entries=entries))

    def _names_moved_by(self, *, entries: list[DayPlanEntry]) -> frozenset[str]:
        """
        :param entries: What is listed.
        :return: Their work, and what the owner did something for on the day.
        """
        return self.names_worked_on.union(entry.task.work_name for entry in entries)

    @staticmethod
    def _steps_of(*, outlooks: tuple[GoalOutlook, ...]) -> frozenset[str]:
        """
        :param outlooks: Some goals.
        :return: The name of each step of them.
        """
        return frozenset(
            name for outlook in outlooks for name in outlook.aim.step_names
        )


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

    review: GoalReview
    """
    How everything the owner aims at stands.
    """

    new_work: NewWorkRule
    """
    When a new idea may be listed.
    """

    ideas_left: int | None
    """
    How many more new ideas that rule lets in, ``None`` for as many as there are.
    """

    next_goal_lead: timedelta
    """
    How long before its last day to start a goal gets a place beside the first one of
    its area.
    """

    last_shown_by_resting_name: dict[str, date] = field(default_factory=dict)
    """
    The last day each piece of work was shown that rests on the day planned, by its
    name.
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
        if not self.fits_week(task=task):
            return HiddenReason.AREA_AT_MOST_SHARE
        if not self._lets_in(task=task):
            return HiddenReason.IDEA_KEPT
        if task.work_name in self.last_shown_by_resting_name:
            return HiddenReason.RESTS
        return HiddenReason.RANKED_LOWER

    def _lets_in(self, *, task: AssessedTask) -> bool:
        """
        :param task: A task not listed.
        :return: Whether the owner's rule on new ideas lets it in; it always does when
            the task is none, and one with a near deadline needs no ended piece.
        """
        if task.state is not WorkState.IDEA:
            return True
        if self.new_work is NewWorkRule.GOALS_ONLY:
            return False
        return (
            self.ideas_left != 0
            or task.is_about_existing_work
            or self.benefit_order.is_due_soon(task=task)
        )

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
        return all(
            self.ledger.has_room_for(area_name=area_name, points=points)
            for area_name, points in task.points_by_area.items()
        )

    def shortfall_reason_of(self, *, area_name: str) -> ShareShortfallReason:
        """
        :param area_name: An area with work in :attr:`unlisted`.
        :return: What keeps the smallest of its work off the list, of that which neither
            rests nor is a kept idea where there is any.
        """
        nearest = [task for task in self.unlisted if task.focus_area_name == area_name]
        for could_be_listed in (self._is_awake, self.fits_week, self._lets_in):
            nearest = [
                task for task in nearest if could_be_listed(task=task)
            ] or nearest
        return self.passing_over_reason_of(
            task=min(nearest, key=lambda task: task.ledger_points)
        )

    def _is_awake(self, *, task: AssessedTask) -> bool:
        """
        :param task: A task not listed.
        :return: Whether it does not rest.
        """
        return task.work_name not in self.last_shown_by_resting_name

    def goals_of_area(self, *, area_name: str) -> AreaGoals | None:
        """
        :param area_name: An area.
        :return: Its goals from the first one on that has work left, listed or not, which
            can be done on the day; ``None`` without any.
        """
        names_left = {entry.task.work_name for entry in self.entries} | {
            task.work_name
            for task in self.unlisted
            if self._is_awake(task=task) and self.fits_week(task=task)
        }
        goals = [
            outlook
            for outlook in self.review.in_order_of_need
            if outlook.aim.goal is not None and outlook.aim.focus_area_name == area_name
        ]
        for position, outlook in enumerate(goals):
            if not names_left.isdisjoint(outlook.aim.step_names):
                return AreaGoals(
                    first=outlook,
                    later=tuple(goals[position + 1 :]),
                    names_worked_on=self.review.knowledge.names_worked_on(
                        day=self.review.ledger.day
                    ),
                    last_start=self.review.ledger.day + self.next_goal_lead,
                )
        return None

    @property
    def _names_behind_earlier_goal(self) -> frozenset[str]:
        """
        The steps that stay off the list because the later goals of their area have the
        one place they share.
        """
        area_names = {
            outlook.aim.focus_area_name
            for outlook in self.review.in_order_of_need
            if outlook.aim.goal is not None
        }
        return frozenset(
            task.work_name
            for area_name in area_names
            if (goals := self.goals_of_area(area_name=area_name)) is not None
            and goals.is_place_taken_by(entries=self.entries)
            for task in self.unlisted
            if task.work_name in goals.later_step_names
            and not self.benefit_order.is_due_soon(task=task)
        )

    def passing_over_reason_of(self, *, task: AssessedTask) -> ShareShortfallReason:
        """
        :param task: One of :attr:`unlisted`.
        :return: What keeps it off the list: what it is itself, else the first entry
            after which it no longer fits, else the full list, for which issues that
            go first and dated work of other areas are named first.
        """
        if not self.fits_week(task=task):
            has_no_room = any(
                not self.ledger.has_room_for(area_name=area_name, points=0)
                for area_name in task.points_by_area
            )
            return (
                ShareShortfallReason.SHARE_USED_UP
                if has_no_room
                else ShareShortfallReason.AREA_AT_MOST_SHARE
            )
        if not self._lets_in(task=task):
            return ShareShortfallReason.ONLY_IDEAS_LEFT
        if not self._is_awake(task=task):
            return ShareShortfallReason.RESTS
        too_large = (
            ShareShortfallReason.NO_ROOM_LEFT
            if self.day_points < self.day_budget
            else ShareShortfallReason.DAY_FULL
        )
        if not replace(self, entries=[]).fits_day(task=task):
            return too_large
        if (
            self.fits_day(task=task)
            and task.work_name in self._names_behind_earlier_goal
        ):
            return ShareShortfallReason.EARLIER_GOAL_FIRST
        decisive_entries = [
            entry
            for position, entry in enumerate(self.entries, start=1)
            if not replace(self, entries=self.entries[:position]).fits_day(task=task)
        ][:1]
        is_list_full = not decisive_entries
        decisive_entries = decisive_entries or self.entries
        if ListingReason.PRIORITY_ISSUE in {
            entry.listed_because for entry in decisive_entries
        }:
            return ShareShortfallReason.PRIORITY_ISSUES_FIRST
        of_other_areas = [
            entry
            for entry in decisive_entries
            if entry.task.focus_area_name != task.focus_area_name
        ]
        if any(entry.listed_because.is_about_deadline for entry in of_other_areas):
            return ShareShortfallReason.DATED_WORK_FIRST
        if is_list_full:
            return ShareShortfallReason.LIST_FULL
        return ShareShortfallReason.OTHER_AREA_FIRST if of_other_areas else too_large

    def add_next(self, *, order: WorkOrder) -> bool:
        """
        List the first task of *order* among those :meth:`_choice_among` names.

        :param order: The order proposing the task.
        :return: Whether any task was left that fits and may be listed.
        """
        fitting = self._fitting
        awake = [task for task in fitting if self._is_awake(task=task)]
        resting = [task for task in fitting if task not in awake]
        choice = self._choice_of_priority_issue() or self._choice_among(
            fitting=[*awake, *self._woken_for_areas(resting=resting)]
        )
        if choice is None and not self.entries:
            choice = self._choice_among(fitting=self._longest_resting(tasks=resting))
        if choice is None:
            return False
        self._list_first_of(choice=choice, order=order, awake=awake)
        return True

    def add_step_of(self, *, outlook: GoalOutlook, order: WorkOrder) -> bool:
        """
        List the first step of a goal that comes after the day's first one.

        :param outlook: How the goal stands.
        :param order: The order proposing the step.
        :return: Whether any is ready that fits and does not rest.
        """
        awake = [task for task in self._fitting if self._is_awake(task=task)]
        steps = [task for task in awake if task.work_name in outlook.aim.step_names]
        if not steps:
            return False
        self._list_first_of(
            choice=ListingChoice(
                listed_because=ListingReason.NEXT_GOAL,
                tasks=steps,
                are_goal_steps=True,
            ),
            order=order,
            awake=awake,
        )
        return True

    def without(self, *, entry: DayPlanEntry) -> DayPlanDraft:
        """
        :param entry: One of :attr:`entries`, no new idea.
        :return: The list without it, whose task may be listed again.
        """
        others = [listed for listed in self.entries if listed is not entry]
        return replace(
            self,
            ledger=self._ledger_holding(entries=others),
            unlisted=[*self.unlisted, entry.task],
            entries=others,
        )

    @property
    def _fitting(self) -> list[AssessedTask]:
        """
        The tasks not listed that fit the day and the week and for which no earlier goal
        comes first.
        """
        names_behind = self._names_behind_earlier_goal
        return [
            task
            for task in self.unlisted
            if self.fits_day(task=task)
            and self.fits_week(task=task)
            and task.work_name not in names_behind
        ]

    def _list_first_of(
        self, *, choice: ListingChoice, order: WorkOrder, awake: list[AssessedTask]
    ) -> None:
        """
        :param choice: The tasks the next entry comes from.
        :param order: The order proposing one of them.
        :param awake: The tasks that fit and do not rest.
        """
        task, *others = (
            self.review.next_steps_among(tasks=choice.tasks)
            if choice.are_goal_steps
            else order.arrange(tasks=choice.tasks)
        )
        listed_because = choice.listed_because
        placed_because = (
            PlacingReason.NEXT_STEP
            if choice.are_goal_steps
            else order.placing_reason_of(task=task, others=others)
        )
        first_review = self._review_before(task=task, awake=awake, order=order)
        if first_review.unsent_comment_count > task.unsent_comment_count:
            listed_because = ListingReason.REVIEW_BEGUN
            placed_because = PlacingReason.REVIEW_BEGUN
        elif first_review is not task:
            placed_because = PlacingReason.BELOW_IN_STACK
        task = first_review
        if (
            listed_because is ListingReason.NEAR_DEADLINE
            and task.frees_dated_work_first
        ):
            listed_because = ListingReason.FREES_DATED_WORK
        contributions = self.benefit_order.explain(task=task)
        idea_case = None
        if task.is_new_idea and not listed_because.is_about_deadline:
            idea_case = NewIdeaCase(
                task=task,
                admission=self._admission_of(task=task, listed_because=listed_because),
                contributions=contributions,
            )
        self._append(
            entry=DayPlanEntry(
                task=task,
                proposed_by=order.strategy,
                listed_because=listed_because,
                placed_because=placed_because,
                contributions=contributions,
                idea_case=idea_case,
            )
        )

    def keep(self, *, standing: StandingEntry) -> None:
        """
        List a task that an earlier list of the day had, whatever comes before it now.

        :param standing: That entry, without effect when its task is not in
            :attr:`unlisted`.
        """
        task = next(
            (task for task in self.unlisted if task.work_name == standing.work_name),
            None,
        )
        if task is None:
            return
        self._append(
            entry=DayPlanEntry(
                task=task,
                proposed_by=standing.proposed_by,
                listed_because=standing.listed_because,
                placed_because=standing.placed_because,
                contributions=self.benefit_order.explain(task=task),
            )
        )

    def _append(self, *, entry: DayPlanEntry) -> None:
        """
        :param entry: The next entry, whose task is in :attr:`unlisted`.
        """
        task = entry.task
        self.unlisted.remove(task)
        self.entries.append(entry)
        if task.is_new_idea and not task.is_about_existing_work and self.ideas_left:
            self.ideas_left -= 1
        self.ledger = self._ledger_holding(entries=self.entries)

    def _ledger_holding(self, *, entries: list[DayPlanEntry]) -> WeeklyLedger:
        """
        :param entries: What a list holds.
        :return: The week's work done before the day, with theirs.
        """
        ledger = self.review.ledger
        for entry in entries:
            for area_name, points in entry.task.points_by_area.items():
                ledger = ledger.with_planned(
                    area_name=area_name,
                    points=points,
                    task_kind=entry.task.task_kind,
                )
        return ledger

    def _choice_of_priority_issue(self) -> ListingChoice | None:
        """
        :return: The oldest issue not listed yet that goes before all other work,
            whether or not the day and the week have room for it; ``None`` without any.
        """
        oldest = min(
            (task for task in self.unlisted if task.priority_issue is not None),
            key=lambda task: task.priority_issue.opened_at,
            default=None,
        )
        if oldest is None:
            return None
        return ListingChoice(
            listed_because=ListingReason.PRIORITY_ISSUE, tasks=[oldest]
        )

    def _review_before(
        self, *, task: AssessedTask, awake: list[AssessedTask], order: WorkOrder
    ) -> AssessedTask:
        """
        :param task: The task the list would take.
        :param awake: The tasks that fit and do not rest.
        :param order: The order proposing it.
        :return: What the owner reviews before it: a review they began and never sent,
            else the lowest of its stack; the task itself when it is no new review.
        """
        if (
            task.task_kind is not TaskKind.REVIEW
            or task.open_pull_request is None
            or task.unsent_comment_count > 0
        ):
            return task
        reviews = [
            other
            for other in awake
            if other.task_kind is TaskKind.REVIEW
            and other.open_pull_request is not None
        ]
        begun = [review for review in reviews if review.unsent_comment_count > 0]
        if begun:
            return order.arrange(tasks=begun)[0]
        review_by_name = {
            review.work_name: review for review in reviews if review is not task
        }
        lowest, below = task, task
        while below is not None:
            lowest = below
            below = next(
                (
                    review_by_name.pop(name)
                    for name in lowest.names_waited_for
                    if name in review_by_name
                ),
                None,
            )
        return lowest

    def _woken_for_areas(self, *, resting: list[AssessedTask]) -> list[AssessedTask]:
        """
        :param resting: The tasks that fit but rest.
        :return: For each area below its least share that has nothing else to do, the
            one of them it was longest without.
        """
        areas_with_other_work = {
            task.focus_area_name
            for task in self.unlisted
            if self._is_awake(task=task) and self._lets_in(task=task)
        }
        area_names = dict.fromkeys(
            task.focus_area_name
            for task in resting
            if task.focus_area_name is not None
            and task.focus_area_name not in areas_with_other_work
        )
        return [
            task
            for area_name in area_names
            if self.ledger.points_missing_for(area_name=area_name) > 0
            for task in self._longest_resting(
                tasks=[task for task in resting if task.focus_area_name == area_name]
            )
        ]

    def _longest_resting(self, *, tasks: list[AssessedTask]) -> list[AssessedTask]:
        """
        :param tasks: Tasks that rest.
        :return: The one not shown for the longest time, none without any.
        """
        return sorted(
            tasks, key=lambda task: self.last_shown_by_resting_name[task.work_name]
        )[:1]

    def _admission_of(
        self, *, task: AssessedTask, listed_because: ListingReason
    ) -> IdeaAdmission:
        """
        :param task: A new idea.
        :param listed_because: Why the list takes it.
        :return: Why it offers a new one at all.
        """
        if task.is_about_existing_work:
            return IdeaAdmission.ABOUT_EXISTING_WORK
        if listed_because is ListingReason.IDEAS_ONLY:
            return IdeaAdmission.DAY_IS_EMPTY
        if self.new_work is NewWorkRule.FREE:
            return IdeaAdmission.FREE
        if self.ideas_left:
            return IdeaAdmission.PIECE_ENDED
        return IdeaAdmission.AREA_HAS_NOTHING_ELSE

    @property
    def listed_states(self) -> frozenset[WorkState]:
        """
        The states some entry is in.
        """
        return frozenset(entry.task.state for entry in self.entries)

    def _choice_among(self, *, fitting: list[AssessedTask]) -> ListingChoice | None:
        """
        :param fitting: The tasks that fit the day and the week.
        :return: Those the next entry comes from: of an area behind its least share,
            which has the first place, of the nearest deadline, then of that area until
            it has what it needs a day, of an area that waited too long, one step
            towards an aim, one begun piece, then by :meth:`_choice_by_state`.
        """
        behind = self._choice_behind_least_share(fitting=fitting)
        if behind is not None and not self._lists_area_of(task=behind.tasks[0]):
            area_name = behind.tasks[0].focus_area_name
            due_in_area = self._nearest_due_among(
                tasks=[task for task in fitting if task.focus_area_name == area_name]
            )
            if not due_in_area:
                return behind
            return ListingChoice(
                listed_because=ListingReason.NEAR_DEADLINE, tasks=due_in_area
            )
        if due_first := self._nearest_due_among(tasks=fitting):
            return ListingChoice(
                listed_because=ListingReason.NEAR_DEADLINE, tasks=due_first
            )
        if behind is not None and not self.ledger.has_enough_today(
            area_name=behind.tasks[0].focus_area_name
        ):
            return behind
        waiting_too_long = self._choice_of_area_by(
            fitting=fitting,
            chosen_area=self.ledger.area_waiting_too_long,
            listed_because=ListingReason.AREA_WAITED_LONGEST,
        )
        if waiting_too_long is not None:
            return waiting_too_long
        for state, listed_because in REASON_BY_WANTED_STATE.items():
            tasks = [task for task in fitting if task.state is state]
            if tasks and state not in self.listed_states:
                return ListingChoice(
                    listed_because=listed_because,
                    tasks=tasks,
                    are_goal_steps=state is WorkState.AIMED,
                )
        return behind or self._choice_by_state(fitting=fitting)

    def _lists_area_of(self, *, task: AssessedTask) -> bool:
        """
        :param task: A task not listed.
        :return: Whether an entry is already of its area.
        """
        return any(
            entry.task.focus_area_name == task.focus_area_name for entry in self.entries
        )

    def _nearest_due_among(self, *, tasks: list[AssessedTask]) -> list[AssessedTask]:
        """
        :param tasks: Tasks that may be listed.
        :return: Those due soon that share the nearest deadline, without the work of a
            goal or a wanted result out of reach.
        """
        outlooks = self.review.outlook_by_work_name
        return self.benefit_order.nearest_due(
            tasks=[
                task
                for task in tasks
                if self._lets_in(task=task)
                and (
                    (outlook := outlooks.get(task.work_name)) is None
                    or outlook.is_within_reach
                    or not outlook.aim.is_result_wanted
                )
            ]
        )

    def _choice_behind_least_share(
        self, *, fitting: list[AssessedTask]
    ) -> ListingChoice | None:
        """
        :param fitting: The tasks that fit the day and the week.
        :return: Those of the area furthest behind its least share, ``None`` without one.
        """
        return self._choice_of_area_by(
            fitting=fitting,
            chosen_area=self.ledger.area_furthest_behind,
            listed_because=ListingReason.AREA_BEHIND_LEAST_SHARE,
        )

    def _choice_of_area_by(
        self,
        *,
        fitting: list[AssessedTask],
        chosen_area: Callable[..., str | None],
        listed_because: ListingReason,
    ) -> ListingChoice | None:
        """
        :param fitting: The tasks that fit the day and the week.
        :param chosen_area: What names the area to serve of those given to it.
        :param listed_because: Why the area is served now.
        :return: Those to take of that area, ``None`` when no area is to be served.
        """
        choices = {
            area_name: self._choice_in_area(
                fitting=fitting, area_name=area_name, listed_because=listed_because
            )
            for area_name in dict.fromkeys(task.focus_area_name for task in fitting)
            if area_name is not None
        }
        area_name = chosen_area(
            area_names=tuple(
                area_name for area_name, choice in choices.items() if choice is not None
            )
        )
        return None if area_name is None else choices[area_name]

    def _holds_other_than_ideas(self, *, tasks: Iterable[AssessedTask]) -> bool:
        """
        :param tasks: Tasks not listed.
        :return: Whether one of them is no idea and its area has room for it this week.
        """
        return any(
            task.state is not WorkState.IDEA and self.fits_week(task=task)
            for task in tasks
        )

    def _choice_in_area(
        self,
        *,
        fitting: list[AssessedTask],
        area_name: str,
        listed_because: ListingReason,
    ) -> ListingChoice | None:
        """
        :param fitting: The tasks that fit the day and the week.
        :param area_name: The area of one of them at least.
        :param listed_because: Why the area is served now.
        :return: Those of the area that are aimed at, else begun, else ideas the rule
            lets in; unless it lets in none at all, any idea once nothing of the area is
            aimed at or begun. ``None`` when only kept ideas are left.
        """
        in_area = [task for task in fitting if task.focus_area_name == area_name]
        for state in (WorkState.AIMED, WorkState.HALF_FINISHED):
            if tasks := [task for task in in_area if task.state is state]:
                return ListingChoice(
                    listed_because=listed_because,
                    tasks=tasks,
                    are_goal_steps=state is WorkState.AIMED,
                )
        let_in = [task for task in in_area if self._lets_in(task=task)]
        about_existing_work = [task for task in let_in if task.is_about_existing_work]
        tasks = about_existing_work or let_in
        if (
            not tasks
            and self.new_work is not NewWorkRule.GOALS_ONLY
            and not self._holds_other_than_ideas(
                tasks=(
                    task for task in self.unlisted if task.focus_area_name == area_name
                )
            )
        ):
            tasks = in_area
        if not tasks:
            return None
        return ListingChoice(listed_because=listed_because, tasks=tasks)

    def _choice_by_state(self, *, fitting: list[AssessedTask]) -> ListingChoice | None:
        """
        :param fitting: The tasks that fit the day and the week.
        :return: The aimed ones, else the begun ones, else decisions and reviews about
            existing work, else as many ideas as the rule lets in; all but the aimed
            ones together where it lets in every idea.
        """
        by_state = {
            state: [task for task in fitting if task.state is state]
            for state in WorkState
        }
        if aimed := by_state[WorkState.AIMED]:
            return ListingChoice(
                listed_because=ListingReason.GOAL_STEP, tasks=aimed, are_goal_steps=True
            )
        begun, ideas = by_state[WorkState.HALF_FINISHED], by_state[WorkState.IDEA]
        if self.new_work is NewWorkRule.FREE and ideas:
            return ListingChoice(
                listed_because=ListingReason.RANK, tasks=[*begun, *ideas]
            )
        if begun:
            return ListingChoice(
                listed_because=ListingReason.HALF_FINISHED, tasks=begun
            )
        let_in = [task for task in ideas if self._lets_in(task=task)]
        if about_existing_work := [
            task for task in let_in if task.is_about_existing_work
        ]:
            return ListingChoice(
                listed_because=ListingReason.ABOUT_EXISTING_WORK,
                tasks=about_existing_work,
            )
        if let_in:
            return ListingChoice(
                listed_because=ListingReason.IDEA_ADMITTED, tasks=let_in
            )
        if (
            not ideas
            or self.new_work is NewWorkRule.GOALS_ONLY
            or self.listed_states - {WorkState.IDEA}
            or self._holds_other_than_ideas(tasks=self.unlisted)
        ):
            return None
        return ListingChoice(listed_because=ListingReason.IDEAS_ONLY, tasks=ideas)


@dataclass(frozen=True, kw_only=True)
class NextGoalPlace:
    """
    Keeps one place a day of each area for the goal after the one that fills the others.
    """

    draft: DayPlanDraft
    """
    The filled list.
    """

    order: WorkOrder
    """
    The order proposing what takes the place.
    """

    most_entries: int
    """
    The most entries the list holds.
    """

    may_replace: bool
    """
    Whether an entry may give way where the list has no room.
    """

    @property
    def filled_draft(self) -> DayPlanDraft:
        """
        The list with a step of the next goal of each area that has one ready.
        """
        draft = self.draft
        for area_name in draft.ledger.policy.focus_area_names:
            draft = replace(self, draft=draft)._filled_for(area_name=area_name)
        return draft

    def _filled_for(self, *, area_name: str) -> DayPlanDraft:
        """
        :param area_name: An area.
        :return: The list with a step of the area's next goal that starts soon, as it was
            where the day moves a later goal of the area already.
        """
        goals = self.draft.goals_of_area(area_name=area_name)
        if goals is None or goals.is_one_moved_by(entries=self.draft.entries):
            return self.draft
        drafts = tuple(self._drafts_with_room(first=goals.first))
        for outlook in goals.starting_soon:
            for draft in drafts:
                if draft.add_step_of(outlook=outlook, order=self.order):
                    return draft
        return self.draft

    def _drafts_with_room(self, *, first: GoalOutlook) -> Iterator[DayPlanDraft]:
        """
        :param first: The goal that fills the area's places.
        :return: A copy of the list while it has a place left, then one without the last
            entry of the goal that may give way; its first one, begun work and work with a
            near deadline never do.
        """
        if len(self.draft.entries) < self.most_entries:
            yield replace(
                self.draft,
                entries=[*self.draft.entries],
                unlisted=[*self.draft.unlisted],
            )
        if not self.may_replace:
            return
        steps = [
            entry
            for entry in self.draft.entries
            if entry.task.work_name in first.aim.step_names
        ]
        replaceable = [
            entry
            for entry in steps[1:]
            if entry.listed_because is not ListingReason.PRIORITY_ISSUE
            and not entry.listed_because.is_about_deadline
            and not self.draft.benefit_order.is_due_soon(task=entry.task)
            and not self._is_begun(task=entry.task)
        ]
        if replaceable:
            yield self.draft.without(entry=replaceable[-1])

    def _is_begun(self, *, task: AssessedTask) -> bool:
        """
        :param task: A listed task.
        :return: Whether the owner began it: a review by writing comments, any other
            task once its work is.
        """
        if task.task_kind is TaskKind.REVIEW:
            return task.unsent_comment_count > 0
        observed = self.draft.review.knowledge.observations.work_by_name.get(
            task.work_name
        )
        return not task.starts_new_work or (
            observed is not None and observed.is_started
        )


@dataclass(frozen=True, kw_only=True)
class AreaShortOfLeastShare:
    """
    An area that misses points of its least share before the day's list, with the work
    there is to take them.
    """

    focus_area_name: str
    """
    The area.
    """

    draft: DayPlanDraft
    """
    The filled list.
    """

    tasks: tuple[AssessedTask, ...]
    """
    The area's tasks, those set aside included.
    """

    waiting_areas: tuple[str | None, ...]
    """
    The area of each piece of waiting work, ``None`` where nothing says.
    """

    @property
    def listed_points(self) -> float:
        """
        The points the list gives the area.
        """
        return sum(
            entry.task.points_for_each_area
            for entry in self.draft.entries
            if entry.task.focus_area_name == self.focus_area_name
        )

    @property
    def missing_points(self) -> float:
        """
        The points it misses before the list.
        """
        return (
            self.draft.ledger.points_missing_for(area_name=self.focus_area_name)
            + self.listed_points
        )

    @property
    def ready_points(self) -> float:
        """
        The points of its ready work known to be useful, listed or not.
        """
        return sum(
            task.points_for_each_area
            for task in self.tasks
            if task.is_known_useful and task.is_listable
        )

    @property
    def points_out_of_reach(self) -> float:
        """
        The points it misses that no ready work known to be useful can give, 0 or below
        when enough is ready.
        """
        return self.missing_points - self.ready_points

    @property
    def is_given_enough(self) -> bool:
        """
        Whether it takes as much on the day as it needs a day, or has no useful work left
        that is ready.
        """
        return (
            self.ready_points == self.listed_points
            or self.draft.ledger.has_enough_today(area_name=self.focus_area_name)
        )

    def findings(self) -> Iterator[LeastShareOutOfReach | LeastShareNotServed]:
        """
        :return: That too little useful work is ready for it, then that the list leaves
            out some it needs.
        """
        if self.points_out_of_reach > 0:
            yield LeastShareOutOfReach(
                focus_area_name=self.focus_area_name,
                missing_points=self.missing_points,
                ready_points=self.ready_points,
                unjudged_task_count=sum(
                    task.is_usefulness_open and task.is_listable for task in self.tasks
                ),
                waiting_task_count=self.waiting_areas.count(self.focus_area_name),
                waiting_without_area_count=self.waiting_areas.count(None),
                set_aside_task_count=sum(
                    task.set_aside_reason is not None for task in self.tasks
                ),
            )
        if not self.is_given_enough:
            yield LeastShareNotServed(
                focus_area_name=self.focus_area_name,
                missing_points=self.missing_points,
                listed_points=self.listed_points,
                ready_points=self.ready_points - self.listed_points,
                reason=self.draft.shortfall_reason_of(area_name=self.focus_area_name),
            )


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

    most_left_out_named: int = 2
    """
    How many pieces of work the list names that it left out.
    """

    rhythm: WeeklyRhythm = WeeklyRhythm()
    """
    How the owner's weeks run.
    """

    new_work: NewWorkRule = NewWorkRule.FREE
    """
    When work nobody began and nothing aims at may be listed.
    """

    fallback: ExtraWork | None = None
    """
    What a list holds that would be empty, ``None`` to leave it empty.
    """

    next_goal_lead: timedelta = timedelta(weeks=4)
    """
    How long before its last day to start the goal after the first one of its area gets
    one place a day.
    """

    time_until_asked_again: timedelta = timedelta(weeks=8)
    """
    How long the owner is not asked about work they said they still want.
    """

    standing: tuple[StandingEntry, ...] = ()
    """
    What an earlier list of the day had, in its order: what is still ready of it stands
    before everything that comes in, none for the day's first list.
    """

    @property
    def day(self) -> date:
        """
        The day being planned.
        """
        return self.benefit_order.day

    @cached_property
    def _area_scope(self) -> AreaScope:
        """
        The rule giving each piece of work its areas.
        """
        return self.knowledge.area_scope_under(policy=self.policy)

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
        waiting = tuple(waiting)
        review = self._review_of(tasks=tasks, waiting=waiting)
        assessed = review.tasks
        listable = [task for task in assessed if task.is_listable]
        draft = self._filled_draft(listable=listable, review=review)
        short_areas = self._areas_short_of_least_share(
            draft=draft, assessed=assessed, waiting=waiting
        )
        questions = self._questions_about(
            listable=listable, draft=draft, short_areas=short_areas
        )
        asked = {entry.task.work_reference for entry in questions}
        unlisted_reasons = [
            *((task, draft.unlisted_reason_of(task=task)) for task in draft.unlisted),
            *(
                (task, HiddenReason.BENEFIT_UNKNOWN)
                for task in listable
                if task.is_usefulness_open and task.work_reference not in asked
            ),
        ]
        hidden_reasons = [
            *(work.reason for work in waiting),
            *(
                HiddenReason.TRACKS_PLAN if task.tracks_plan else task.left_out_reason
                for task in assessed
                if not task.is_listable
            ),
            *(HiddenReason.HELPS_NOBODY for task in listable if task.helps_nobody),
            *(reason for _, reason in unlisted_reasons),
        ]
        open_work = OpenWork(knowledge=self.knowledge, tasks=assessed, day=self.day)
        held_off, next_held_off = self._held_off_names(assessed=assessed, review=review)
        owner_questions = OwnerQuestions(
            knowledge=self.knowledge,
            tasks=assessed,
            benefit_order=self.benefit_order,
            outlooks=review.outlooks,
            listed_names=frozenset(entry.task.work_name for entry in draft.entries),
            held_off_names=held_off,
            next_held_off_names=next_held_off,
        )
        entries = (
            self._in_standing_order(entries=(*draft.entries, *questions))
            or self._fallback_entries()
        )
        return DayPlan(
            day=self.day,
            entries=entries,
            findings=(
                *self._passed_deadlines(listable=listable),
                *(
                    finding
                    for outlook in review.outlooks
                    for finding in outlook.findings()
                ),
                *self._empty_day_findings(draft=draft),
                *(
                    DatedWorkNotListed(
                        title=task.title,
                        deadline=task.deadline,
                        day=self.day,
                        reason=reason,
                    )
                    for task, reason in (
                        *unlisted_reasons,
                        *self._absent_with_reasons(assessed=assessed),
                    )
                    if self.benefit_order.is_due_soon(task=task)
                ),
                *self._week_findings(
                    draft=draft, short_areas=short_areas, ledger=review.ledger
                ),
                *self._input_findings(
                    assessed=assessed,
                    listable=listable,
                    waiting=waiting,
                    built_on=built_on,
                ),
            ),
            hidden_counts=dict(Counter(hidden_reasons)),
            outlooks=review.outlooks,
            paces=review.paces,
            pace_of_all_areas=review.finished.pace,
            outlook_by_work_name=review.outlook_by_work_name,
            open_work=open_work,
            questions=tuple(owner_questions.about_open_work(open_work=open_work)),
            ends_not_asked_count=owner_questions.count_ends_not_asked(
                open_work=open_work
            ),
            account=self._account(review=review, draft=draft, entries=entries),
        )

    def _account(
        self,
        *,
        review: GoalReview,
        draft: DayPlanDraft,
        entries: tuple[DayPlanEntry, ...],
    ) -> ListAccount:
        """
        :param review: The day before the list.
        :param draft: The filled list.
        :param entries: What the day shows.
        :return: Why the list is as it is.
        """
        to_work_on = [entry.task for entry in entries if entry.question is None]
        listed = Counter(task.focus_area_name for task in to_work_on)
        put_off = [
            task
            for task, reason in self._absent_with_reasons(assessed=review.tasks)
            if reason is AbsenceReason.PUT_OFF
        ]
        reason_by_area = {
            **{
                task.focus_area_name: ShareShortfallReason.PUT_OFF
                for task in put_off
                if task.is_worth_listing
            },
            **{
                area_name: draft.shortfall_reason_of(area_name=area_name)
                for area_name in {task.focus_area_name for task in draft.unlisted}
            },
        }
        left_out = [
            *((task, ShareShortfallReason.PUT_OFF) for task in put_off),
            *(
                (task, draft.passing_over_reason_of(task=task))
                for task in self.benefit_order.arrange(tasks=draft.unlisted)
            ),
        ]
        return ListAccount(
            done_points=draft.logged_points,
            listed_points=sum(task.ledger_points for task in to_work_on),
            areas=tuple(
                AreaAccount(
                    focus_area_name=area_name,
                    least_points=draft.ledger.least_points_of(area_name=area_name),
                    most_points=draft.ledger.most_points_of(area_name=area_name),
                    counted_points=review.ledger.points_of(area_name=area_name),
                    listed_count=listed[area_name],
                    shortfall_reason=reason_by_area.get(area_name),
                )
                for area_name in self.policy.focus_area_names
            ),
            left_out=tuple(
                LeftOutWork(work=task.work_reference, reason=reason)
                for task, reason in left_out[: self.most_left_out_named]
            ),
            priority_issue_count=(
                sum(task.priority_issue is not None for task in to_work_on)
                if self.knowledge.settings.priority_issue_authors
                else None
            ),
            unread_repository_count=self.knowledge.observations.unread_repository_count,
        )

    def _in_standing_order(
        self, *, entries: tuple[DayPlanEntry, ...]
    ) -> tuple[DayPlanEntry, ...]:
        """
        :param entries: What the day shows.
        :return: The entries of :attr:`standing` in their order, then the others.
        """
        place_by_name = {
            entry.work_name: place for place, entry in enumerate(self.standing)
        }
        return tuple(
            sorted(
                entries,
                key=lambda entry: place_by_name.get(
                    entry.task.work_name, len(place_by_name)
                ),
            )
        )

    def _review_of(
        self, *, tasks: Iterable[WorkTask], waiting: tuple[WaitingWork, ...]
    ) -> GoalReview:
        """
        :param tasks: What the ranking says the owner can do now.
        :param waiting: The work that waits on someone else.
        :return: All of it assessed, with how their aims stand.
        """
        return GoalReview.from_assessed(
            knowledge=self.knowledge,
            tasks=self.knowledge.assess(
                tasks=self.knowledge.own_tasks(ranked=tasks, waiting=waiting),
                policy=self.policy,
                day=self.day,
            ),
            policy=self.policy,
            day=self.day,
            rhythm=self.rhythm,
        )

    @staticmethod
    def _absent_with_reasons(
        *, assessed: tuple[AssessedTask, ...]
    ) -> Iterator[tuple[AssessedTask, AbsenceReason]]:
        """
        :param assessed: Every task there is.
        :return: Each one that is off the list for now and not over, with why.
        """
        for task in assessed:
            reason = task.absence_reason
            if reason is not None and not (task.is_never_listed or reason.is_over):
                yield task, reason

    def _fallback_entries(self) -> tuple[DayPlanEntry, ...]:
        """
        :return: :attr:`fallback` as the only entry, none without one, on the day it was
            done or while it is put off.
        """
        if self.fallback is None:
            return ()
        (task,) = self.knowledge.assess(
            tasks=(ExtraWorkTask(extra=self.fallback),),
            policy=self.policy,
            day=self.day,
        )
        step = WorkStep(work_name=task.work_name, task_kind=task.task_kind)
        if (
            task.absence_reason
            in (AbsenceReason.PUT_OFF, AbsenceReason.PUT_OFF_FOR_GOOD)
            or self.knowledge.work_log.last_day_by_step.get(step) == self.day
        ):
            return ()
        return (
            DayPlanEntry(
                task=task,
                proposed_by=self.benefit_order.strategy,
                listed_because=ListingReason.NOTHING_ELSE,
                placed_because=PlacingReason.ONLY_CHOICE,
                contributions=self.benefit_order.explain(task=task),
            ),
        )

    @staticmethod
    def _empty_day_findings(*, draft: DayPlanDraft) -> Iterator[IdeasFillDay]:
        """
        :param draft: The filled list.
        :return: That it holds new ideas because nothing else could be done, if so.
        """
        if any(
            entry.listed_because is ListingReason.IDEAS_ONLY for entry in draft.entries
        ):
            yield IdeasFillDay()

    def _held_off_names(
        self, *, assessed: Iterable[AssessedTask], review: GoalReview
    ) -> tuple[tuple[str, ...], tuple[str, ...]]:
        """
        :param assessed: Everything the owner can do now.
        :param review: How everything the owner aims at stands.
        :return: The name of each piece of work that may be finished and would else be on
            the day's list, then of each that would be on the next or that the owner was
            asked about already.
        """
        held_off = {
            task.work_name
            for task in assessed
            if not task.is_never_listed
            and task.absence_reason is AbsenceReason.MAY_BE_FINISHED
        }
        if not held_off:
            return (), ()
        candidates = [
            replace(task, absence_reason=None) if task.work_name in held_off else task
            for task in assessed
            if task.is_listable or task.work_name in held_off
        ]
        names = [
            entry.task.work_name
            for entry in self._filled_draft(listable=candidates, review=review).entries
        ]
        next_names = [
            entry.task.work_name
            for entry in self._filled_draft(
                listable=[task for task in candidates if task.work_name not in names],
                review=review,
            ).entries
        ]
        asked_names = sorted(
            name
            for name in held_off.difference(names, next_names)
            if self.knowledge.first_day_asked_if_finished(work_name=name) is not None
        )
        return (
            tuple(name for name in names if name in held_off),
            (*(name for name in next_names if name in held_off), *asked_names),
        )

    def _filled_draft(
        self, *, listable: list[AssessedTask], review: GoalReview
    ) -> DayPlanDraft:
        """
        :param listable: Every task that may be listed.
        :param review: How everything the owner aims at stands.
        :return: The day's list, filled with those known to be useful.
        """
        ledger = review.ledger
        draft = DayPlanDraft(
            ledger=ledger,
            benefit_order=self.benefit_order,
            unlisted=[task for task in listable if task.is_worth_listing],
            logged_points=ledger.points_by_area(
                first_day=self.day, last_day=self.day
            ).total(),
            review=review,
            new_work=self.new_work,
            next_goal_lead=self.next_goal_lead,
            ideas_left=NewIdeaAllowance(
                rule=self.new_work, knowledge=self.knowledge
            ).count,
            last_shown_by_resting_name=self._last_shown_by_resting_name(
                listable=listable, review=review
            ),
        )
        for entry in self.standing:
            draft.keep(standing=entry)
        self._fill(draft=draft)
        draft = NextGoalPlace(
            draft=draft,
            order=self.orders[0],
            most_entries=self.most_tasks_a_day,
            may_replace=not self.standing,
        ).filled_draft
        self._fill(draft=draft)
        return draft

    def _fill(self, *, draft: DayPlanDraft) -> None:
        """
        :param draft: A list, which takes what the orders propose until it is full.
        """
        for position in range(len(draft.entries), self.most_tasks_a_day):
            if not draft.add_next(order=self.orders[position % len(self.orders)]):
                return

    def _last_shown_by_resting_name(
        self, *, listable: list[AssessedTask], review: GoalReview
    ) -> dict[str, date]:
        """
        :param listable: Every task that may be listed.
        :param review: How everything the owner aims at stands.
        :return: The last day each of them was shown that rests, by its name; one that
            has to begin now for a goal within reach does not.
        """
        last_shown = {}
        for task in listable:
            rest = self.knowledge.last_rest_of(work_name=task.work_name, day=self.day)
            outlook = review.outlook_by_work_name.get(task.work_name)
            has_to_begin = (
                outlook is not None
                and outlook.is_within_reach
                and outlook.start_by is not None
                and outlook.start_by <= self.day
            )
            if rest is not None and rest.holds_on(day=self.day) and not has_to_begin:
                [*_, last_shown[task.work_name]] = self.knowledge.shown.days_of_work(
                    work_name=task.work_name, before=self.day
                )
        return last_shown

    def _questions_about(
        self,
        *,
        listable: list[AssessedTask],
        draft: DayPlanDraft,
        short_areas: tuple[AreaShortOfLeastShare, ...],
    ) -> tuple[DayPlanEntry, ...]:
        """
        :param listable: Every task that may be listed.
        :param draft: The filled list.
        :param short_areas: The areas missing points of their least share, the one with
            the most of them out of reach first.
        :return: The one question of the day, about a task of unknown benefit the owner
            has not answered about: the one :attr:`standing` or an earlier list of the
            day asked about already, else in an area
            below its most share one of the nearest deadline, else of the area whose
            least share is furthest out of reach, else any; none without such a task.
        """
        answered_names = {
            answer.work_name for answer in self.knowledge.page_answers.sentences
        }
        unanswered = {
            task.work_name: task
            for task in listable
            if task.is_usefulness_open
            and task.work_name not in answered_names
            and not self._was_kept_lately(work_name=task.work_name)
        }
        placing_reason_by_name = {
            **{entry.work_name: entry.placed_because for entry in self.standing},
            **dict.fromkeys(
                self.knowledge.shown.names_asked_on(day=self.day),
                PlacingReason.ASKED_TODAY,
            ),
        }
        for name, placed_because in placing_reason_by_name.items():
            if name in unanswered:
                return (
                    self._question_about(
                        task=unanswered[name], placed_because=placed_because
                    ),
                )
        askable = [
            task
            for name, task in unanswered.items()
            if name not in draft.last_shown_by_resting_name
            and draft.ledger.has_room_for(area_name=task.focus_area_name, points=0)
        ]
        tasks_out_of_reach = (
            [task for task in askable if task in area.tasks]
            for area in short_areas
            if area.points_out_of_reach > 0
        )
        candidates = self.benefit_order.nearest_due(tasks=askable) or next(
            filter(None, tasks_out_of_reach), askable
        )
        if not candidates:
            return ()
        task, *others = self.benefit_order.arrange(tasks=candidates)
        return (
            self._question_about(
                task=task,
                placed_because=self.benefit_order.placing_reason_of(
                    task=task, others=others
                ),
            ),
        )

    def _question_about(
        self, *, task: AssessedTask, placed_because: PlacingReason
    ) -> DayPlanEntry:
        """
        :param task: A task of unknown benefit.
        :param placed_because: What put it before the others.
        :return: The question about it.
        """
        return DayPlanEntry(
            task=task,
            proposed_by=self.benefit_order.strategy,
            listed_because=ListingReason.FIND_OUT,
            placed_because=placed_because,
            contributions=self.benefit_order.explain(task=task),
            question=FindOutQuestion.about(task=task),
        )

    def _was_kept_lately(self, *, work_name: str) -> bool:
        """
        :param work_name: A piece of work.
        :return: Whether the owner said less than :attr:`time_until_asked_again` ago
            that they still want it.
        """
        wanted_on = self.knowledge.page_answers.last_day_wanted(work_name=work_name)
        return (
            wanted_on is not None and self.day - wanted_on < self.time_until_asked_again
        )

    def _areas_short_of_least_share(
        self,
        *,
        draft: DayPlanDraft,
        assessed: tuple[AssessedTask, ...],
        waiting: tuple[WaitingWork, ...],
    ) -> tuple[AreaShortOfLeastShare, ...]:
        """
        :param draft: The filled list.
        :param assessed: Every task there is.
        :param waiting: The work that waits on someone else.
        :return: Each area missing points of its least share before the list, the one
            with the most of them out of reach first.
        """
        waiting_areas = self.knowledge.areas_of_waiting(waiting=waiting)
        areas = (
            AreaShortOfLeastShare(
                focus_area_name=target.focus_area_name,
                draft=draft,
                tasks=tuple(
                    task
                    for task in assessed
                    if task.focus_area_name == target.focus_area_name
                    and not task.tracks_plan
                ),
                waiting_areas=waiting_areas,
            )
            for target in self.policy.weekly_targets
        )
        return tuple(
            sorted(
                (area for area in areas if area.missing_points > 0),
                key=lambda area: area.points_out_of_reach,
                reverse=True,
            )
        )

    def _passed_deadlines(
        self, *, listable: list[AssessedTask]
    ) -> tuple[DeadlinePassed, ...]:
        """
        :param listable: Every task that may be listed.
        :return: A finding for each past its deadline, the longest past first.
        """
        passed = [
            DeadlinePassed(title=task.title, deadline=task.deadline, day=self.day)
            for task in listable
            if task.deadline is not None and task.deadline < self.day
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
                title=task.title,
                points=task.points_for_each_area,
                most_points=most_points,
            )
            for task in draft.unlisted
            if (
                most_points := draft.ledger.most_points_of(
                    area_name=task.focus_area_name
                )
            )
            is not None
            and task.points_for_each_area > most_points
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
        self,
        *,
        draft: DayPlanDraft,
        short_areas: tuple[AreaShortOfLeastShare, ...],
        ledger: WeeklyLedger,
    ) -> Iterator[DataclassException]:
        """
        :param draft: The filled list.
        :param short_areas: The areas missing points of their least share.
        :param ledger: The work done, nothing of the list among it.
        :return: What keeps the week from holding its shares: full areas, what the week
            before missed, a work log not kept up, then the areas short of their share.
        """
        yield from self._capped_findings(draft=draft)
        shortfall = draft.ledger.last_week_shortfall
        if shortfall is not None:
            yield shortfall
        yield from draft.ledger.least_shares_missed_last_week
        if self.policy.focus_areas:
            yield from self._work_log_findings(ledger=ledger)
        yield from self._area_scope.writing_findings(
            work_of_the_week=draft.ledger.work_of_the_week
        )
        for area in short_areas:
            yield from area.findings()

    def _work_log_findings(
        self, *, ledger: WeeklyLedger
    ) -> Iterator[NoWorkLogged | WorkLogOutdated | WorkLoggedLater]:
        """
        :param ledger: The work done, nothing of the list among it.
        :return: That the log is empty or was not kept up, then that it holds work of
            days after the one planned.
        """
        log = self.knowledge.work_log
        last_day = ledger.last_day_with_work
        if last_day is None:
            yield NoWorkLogged(file_name=log.file_name)
        elif (
            self.rhythm.count_working_days(after=last_day, until=self.day)
            > self.rhythm.most_working_days_without_log
        ):
            yield WorkLogOutdated(
                file_name=log.file_name, last_day=last_day, day=self.day
            )
        if later_days := log.days_after(day=self.day):
            yield WorkLoggedLater(
                file_name=log.file_name, days=later_days, day=self.day
            )

    def _input_findings(
        self,
        *,
        assessed: tuple[AssessedTask, ...],
        listable: list[AssessedTask],
        waiting: tuple[WaitingWork, ...],
        built_on: date | None,
    ) -> Iterator[DataclassException]:
        """
        :param assessed: Every task there is.
        :param listable: Those that may be listed.
        :param waiting: The work that waits on someone else.
        :param built_on: The day the tasks were found, ``None`` for the day planned.
        :return: What is wrong with the inputs: names of nothing ready, work of no area,
            problems nothing describes, unknown files, then an old ranking.
        """
        yield from self.knowledge.settings.findings_under(policy=self.policy)
        yield from self._area_scope.findings(
            is_any_label_known=any(
                task.focus_area_names
                for task in assessed
                if isinstance(task.root_persistent_entity, RepositoryTask)
            )
        )
        yield from self.knowledge.findings_about_work_not_ready(
            tasks=assessed, waiting=waiting, day=self.day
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
