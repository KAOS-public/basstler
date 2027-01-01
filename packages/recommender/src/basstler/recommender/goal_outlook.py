"""
Whether what the owner aims at can still be ready in time: the points still open, the
steps that can start, and the last day to begin.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from datetime import date, timedelta
from functools import cached_property
from math import ceil

from krrood.exceptions import DataclassException

from basstler.plan.dependencies import ItemReference
from basstler.recommender.absence import AbsenceReason
from basstler.recommender.assessed_task import AssessedTask, OwnerKnowledge
from basstler.recommender.commitments import Commitment
from basstler.recommender.exceptions import (
    GoalFitsPlannedPaceOnly,
    GoalNoLongerFits,
    GoalPaceFinding,
    GoalPaceNotKnown,
    GoalPiecesNotFound,
    GoalWaitsForOtherWork,
)
from basstler.recommender.counted_work import CountedWork
from basstler.recommender.finish_pace import FinishedWork
from basstler.recommender.goals import Goal, GoalFit, WorkResult
from basstler.recommender.priority_policy import PriorityPolicy, SizeBucket
from basstler.recommender.private_inputs import SetAsideReason
from basstler.recommender.weekly_ledger import WeeklyLedger, WeeklyRhythm
from basstler.recommender.weekly_pace import WeeklyPace
from basstler.recommender.work_reference import WorkReference
from basstler.recommender.work_state import WorkState

# %% what is aimed at


@dataclass(frozen=True, kw_only=True)
class Aim:
    """
    A result wanted by a day: a goal, or one piece of work with a day of its own.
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

    reserve_days: int
    """
    The working days before :attr:`deadline` kept free.
    """

    result: WorkResult | None
    """
    What it leaves behind, ``None`` while nobody said.
    """

    work_names: tuple[str, ...]
    """
    The work it takes, what to do first leading.
    """

    goal: Goal | None
    """
    The goal, ``None`` for one piece of work.
    """

    commitment: Commitment | None = None
    """
    The result wanted of one piece of work, ``None`` for a goal and for work that only
    has a day.
    """

    step_names: tuple[str, ...]
    """
    :attr:`work_names`, each directly after what it still waits for.
    """

    @property
    def is_result_wanted(self) -> bool:
        """
        Whether the owner wants more than one piece of work done by its day: a goal, or
        a result of the piece.
        """
        return self.goal is not None or self.commitment is not None

    @classmethod
    def from_goal(cls, *, goal: Goal, step_names: tuple[str, ...]) -> Aim:
        """
        :param goal: A goal.
        :param step_names: Its work, each piece directly after what it still waits for.
        :return: What it wants.
        """
        return cls(
            title=goal.title,
            focus_area_name=goal.focus_area_name,
            deadline=goal.deadline,
            reserve_days=goal.reserve_days,
            result=goal.result,
            work_names=goal.work_names,
            step_names=step_names,
            goal=goal,
        )

    @classmethod
    def from_task(cls, *, task: AssessedTask) -> Aim:
        """
        :param task: A task with a deadline of its own.
        :return: What the owner wants of it: the result they gave it a day for, else
            that it is done.
        """
        commitment = task.commitment
        return cls(
            title=(
                task.plain_title
                if commitment is None
                else commitment.result_text or task.plain_title
            ),
            focus_area_name=task.focus_area_name,
            deadline=task.own_deadline,
            reserve_days=0,
            result=None if commitment is None else commitment.result,
            work_names=(task.work_name,),
            step_names=(task.work_name,),
            goal=None,
            commitment=commitment,
        )


# %% its work


@dataclass(frozen=True, kw_only=True)
class AimedPiece:
    """
    One piece of the work an aim takes.
    """

    work_name: str
    """
    The piece.
    """

    points: int | None
    """
    What is open of it: 0 once it is over, ``None`` when nothing could be found of it.
    """

    is_size_known: bool = True
    """
    Whether anything says how large it is.
    """

    is_ready: bool = False
    """
    Whether today's list may hold it.
    """


# %% how fast it goes


@dataclass(frozen=True, kw_only=True)
class AreaPace:
    """
    How many points a day an area takes, as planned and as it really was.
    """

    ledger: WeeklyLedger
    """
    The shares and the work done, up to the day it is looked at.
    """

    finished: FinishedWork
    """
    The work finished so far.
    """

    focus_area_name: str | None
    """
    The area, ``None`` for work serving none.
    """

    @property
    def planned(self) -> float:
        """
        The points a day the week plans for the area.
        """
        return self.ledger.points_planned_a_day_for(area_name=self.focus_area_name)

    @property
    def planned_week(self) -> float:
        """
        The points a week the week plans for the area.
        """
        return round(self.planned * self.ledger.rhythm.working_days_per_week, 1)

    @property
    def measured_week(self) -> WeeklyPace | None:
        """
        The points a week the area really finished lately, ``None`` when too few weeks
        have finished work of it.
        """
        return self.finished.pace_of(area_name=self.focus_area_name)

    @property
    def measured(self) -> float | None:
        """
        The points a day of the middle one of those weeks, ``None`` without them.
        """
        week = self.measured_week
        if week is None:
            return None
        return week.middle / self.ledger.rhythm.working_days_per_week

    def last_day_to_start(self, *, working_days: int, deadline: date) -> date:
        """
        :param working_days: The working days needed before the deadline is over.
        :param deadline: The last day.
        :return: The last day to begin, the one after the deadline when nothing is
            needed.
        """
        day = deadline + timedelta(days=1)
        while working_days > 0:
            day -= timedelta(days=1)
            working_days -= day.weekday() < self.ledger.rhythm.working_days_per_week
        return day


# %% whether it fits


@dataclass(frozen=True, kw_only=True)
class GoalOutlook:
    """
    What is left of an aim, held against the time left for it.
    """

    aim: Aim
    """
    The aim.
    """

    pieces: tuple[AimedPiece, ...]
    """
    Its work.
    """

    points_due_earlier: int
    """
    The open points of the area's aims that are due before it and are within reach,
    which come first.
    """

    ledger: WeeklyLedger
    """
    The shares and the work done, up to the day it is looked at.
    """

    finished: FinishedWork
    """
    The work finished so far.
    """

    @property
    def open_points(self) -> int:
        """
        The points of what is known to be open.
        """
        return sum(piece.points or 0 for piece in self.pieces)

    @property
    def ready_points(self) -> int:
        """
        Those of :attr:`open_points` that can start today.
        """
        return sum(piece.points or 0 for piece in self.pieces if piece.is_ready)

    @property
    def unsized_count(self) -> int:
        """
        How many open pieces nothing sizes, so that their points are guessed.
        """
        return sum(not piece.is_size_known for piece in self.pieces)

    @property
    def not_found_count(self) -> int:
        """
        How many pieces nothing could be found of.
        """
        return sum(piece.points is None for piece in self.pieces)

    # %% the time

    @property
    def pace(self) -> AreaPace:
        """
        The pace of its area.
        """
        return AreaPace(
            ledger=self.ledger,
            finished=self.finished,
            focus_area_name=self.aim.focus_area_name,
        )

    @property
    def working_days_left(self) -> int:
        """
        The working days from today to the deadline without the reserve, below 0 when
        the reserve is used up.
        """
        days = self.ledger.rhythm.count_working_days(
            after=self.ledger.day - timedelta(days=1), until=self.aim.deadline
        )
        return days - self.aim.reserve_days

    @property
    def _days_needed(self) -> int:
        """
        The working days its open work takes at the planned pace, after what is due
        earlier.
        """
        return ceil(
            round((self.points_due_earlier + self.open_points) / self.pace.planned, 6)
        )

    @property
    def slack_days(self) -> int:
        """
        The working days that may still pass before it has to be begun, below 0 when it
        no longer fits.
        """
        return self.working_days_left - self._days_needed

    @property
    def start_by(self) -> date | None:
        """
        The last day to begin what is open at the planned pace, ``None`` when nothing is
        open.
        """
        if self.open_points == 0:
            return None
        return self.pace.last_day_to_start(
            working_days=self._days_needed + self.aim.reserve_days,
            deadline=self.aim.deadline,
        )

    def _points_that_fit_at(self, *, points_a_day: float) -> int:
        """
        :param points_a_day: A pace.
        :return: The points of its own that fit the working days left at that pace,
            after what is due earlier.
        """
        points = round(self.working_days_left * points_a_day, 6)
        return max(0, int(points) - self.points_due_earlier)

    @property
    def fits_as_planned(self) -> bool:
        """
        Whether what is known to be open fits the working days left at the planned pace.
        """
        return self.open_points == 0 or self.slack_days >= 0

    @property
    def fits(self) -> GoalFit | None:
        """
        Whether the open work fits the working days left at the measured pace: tight
        when only the planned one brings it there, ``None`` when pieces were not found
        or, with work open, the measured pace is not known.
        """
        measured = self.pace.measured
        fits_as_measured = self.open_points == 0 or (
            measured is not None
            and self.open_points <= self._points_that_fit_at(points_a_day=measured)
        )
        if not fits_as_measured and not self.fits_as_planned:
            return GoalFit.NO
        if self.not_found_count > 0:
            return None
        if fits_as_measured:
            return GoalFit.YES
        return None if measured is None else GoalFit.TIGHT

    @property
    def is_within_reach(self) -> bool:
        """
        Whether nothing says that the open work takes longer than the time left at both
        paces.
        """
        return self.fits is not GoalFit.NO

    @property
    def can_still_be_met(self) -> bool:
        """
        Whether nothing says that the open work takes longer than the time left at the
        measured pace, or at the planned one while that is not known.
        """
        return self.fits not in (GoalFit.NO, GoalFit.TIGHT)

    @property
    def pace_finding(self) -> GoalPaceFinding | None:
        """
        That it does not fit, only as planned, or that nobody knows how fast its area
        goes; ``None`` when it fits or pieces of it were not found.
        """
        pace_finding = {
            GoalFit.NO: GoalNoLongerFits,
            GoalFit.TIGHT: GoalFitsPlannedPaceOnly,
        }.get(self.fits)
        if self.fits is None and self.pace.measured is None:
            pace_finding = GoalPaceNotKnown
        if pace_finding is None:
            return None
        return pace_finding(
            title=self.aim.title,
            deadline=self.aim.deadline,
            open_points=self.open_points,
            points_due_earlier=self.points_due_earlier,
            measured_pace=self.pace.measured_week,
            points_that_fit=(
                None
                if self.pace.measured is None
                else self._points_that_fit_at(points_a_day=self.pace.measured)
            ),
            planned_pace=self.pace.planned_week,
            points_that_fit_as_planned=self._points_that_fit_at(
                points_a_day=self.pace.planned
            ),
        )

    def findings(self) -> Iterator[DataclassException]:
        """
        :return: :attr:`pace_finding`, that nothing of it can start, and that pieces
            were not found.
        """
        if self.pace_finding is not None:
            yield self.pace_finding
        if self.open_points > 0 and not any(piece.is_ready for piece in self.pieces):
            yield GoalWaitsForOtherWork(title=self.aim.title)
        if self.not_found_count > 0:
            yield GoalPiecesNotFound(
                title=self.aim.title, piece_count=self.not_found_count
            )


# %% every aim


@dataclass(frozen=True, kw_only=True)
class GoalReview:
    """
    The outlook of everything the owner aims at on one day.
    """

    knowledge: OwnerKnowledge
    """
    What the owner's private inputs say.
    """

    tasks: tuple[AssessedTask, ...]
    """
    Everything the owner can do now, what is kept off the list included.
    """

    ledger: WeeklyLedger
    """
    The shares and the work done, up to the day.
    """

    finished: FinishedWork
    """
    The work finished so far.
    """

    counted: CountedWork
    """
    What the shares of the weeks are made of.
    """

    assumed_size_bucket: SizeBucket
    """
    What work counts as that nothing sizes.
    """

    @classmethod
    def from_assessed(
        cls,
        *,
        knowledge: OwnerKnowledge,
        tasks: Iterable[AssessedTask],
        policy: PriorityPolicy,
        day: date,
        rhythm: WeeklyRhythm,
        longest_lead_days: int = 14,
    ) -> GoalReview:
        """
        :param knowledge: What the owner's private inputs say.
        :param tasks: Everything the owner can do now.
        :param policy: The policy with the owner's settings.
        :param day: The day it is reviewed.
        :param rhythm: How the owner's weeks run.
        :param longest_lead_days: How many days ahead the last day to start an idea with
            a deadline is close enough to aim at it.
        :return: The review, in which such ideas are aimed.
        """
        tasks = tuple(tasks)
        buckets = policy.size_buckets
        # What a whole unsized task counts as, the policy's middle bucket without any.
        assumed_size_bucket = knowledge.usual_size_bucket_under(policy=policy) or next(
            (task.middle_size_bucket for task in tasks), buckets[len(buckets) // 2]
        )
        finished = FinishedWork.from_knowledge(
            knowledge=knowledge,
            policy=policy,
            assumed_size_bucket=assumed_size_bucket,
            day=day,
        )
        counted = CountedWork.from_finished(
            knowledge=knowledge,
            policy=policy,
            finished=finished,
            assumed_size_bucket=assumed_size_bucket,
        )
        ledger = WeeklyLedger(
            policy=policy, day=day, work_done=counted.work_done, rhythm=rhythm
        )
        last_close_day = ledger.day + timedelta(days=longest_lead_days)
        return cls(
            knowledge=knowledge,
            tasks=tuple(
                replace(task, state=WorkState.AIMED)
                if (
                    start_by := cls._last_day_to_start_idea(
                        task=task, ledger=ledger, finished=finished
                    )
                )
                is not None
                and start_by <= last_close_day
                else task
                for task in tasks
            ),
            ledger=ledger,
            finished=finished,
            counted=counted,
            assumed_size_bucket=assumed_size_bucket,
        )

    @staticmethod
    def _last_day_to_start_idea(
        *, task: AssessedTask, ledger: WeeklyLedger, finished: FinishedWork
    ) -> date | None:
        """
        :param task: A task.
        :param ledger: The shares and the work done, up to the day.
        :param finished: The work finished so far.
        :return: The last day to begin it at the measured pace of its area, the planned
            one where none is known; ``None`` when it is no idea with a day to come.
        """
        deadline = task.own_deadline
        if (
            task.state is not WorkState.IDEA
            or deadline is None
            or deadline < ledger.day
        ):
            return None
        pace = AreaPace(
            ledger=ledger, finished=finished, focus_area_name=task.focus_area_name
        )
        return pace.last_day_to_start(
            working_days=ceil(
                round(task.ledger_points / (pace.measured or pace.planned), 6)
            ),
            deadline=deadline,
        )

    @property
    def paces(self) -> tuple[AreaPace, ...]:
        """
        The pace of each area of the policy.
        """
        return tuple(
            AreaPace(
                ledger=self.ledger, finished=self.finished, focus_area_name=area_name
            )
            for area_name in self.ledger.policy.focus_area_names
        )

    @cached_property
    def _task_by_work_name(self) -> dict[str, AssessedTask]:
        """
        Each task by the name of its work.
        """
        return {task.work_name: task for task in self.tasks}

    @cached_property
    def outlooks(self) -> tuple[GoalOutlook, ...]:
        """
        The outlook of each goal aimed at on the day and each piece aimed at by itself,
        the earliest deadline first.
        """
        aims = (
            *(
                Aim.from_goal(goal=goal, step_names=step_names)
                for goal, step_names in self.knowledge.step_names_by_goal.items()
                if goal.is_aimed_at_on(day=self.ledger.day)
            ),
            *(
                Aim.from_task(task=task)
                for task in self.tasks
                if task.state is WorkState.AIMED
                and (task.commitment is not None or not task.goals)
                and not task.is_never_listed
            ),
        )
        outlooks: list[GoalOutlook] = []
        for aim in sorted(aims, key=lambda aim: aim.deadline):
            earlier = {
                piece.work_name: piece.points or 0
                for outlook in outlooks
                if outlook.is_within_reach
                and outlook.aim.focus_area_name == aim.focus_area_name
                for piece in outlook.pieces
                if piece.work_name not in aim.work_names
            }
            outlooks.append(
                GoalOutlook(
                    aim=aim,
                    pieces=tuple(
                        self._piece_named(work_name=work_name)
                        for work_name in aim.work_names
                    ),
                    points_due_earlier=sum(earlier.values()),
                    ledger=self.ledger,
                    finished=self.finished,
                )
            )
        return tuple(outlooks)

    @cached_property
    def in_order_of_need(self) -> tuple[GoalOutlook, ...]:
        """
        :attr:`outlooks`, those within reach first and of these the aim due first.
        """
        return tuple(
            sorted(self.outlooks, key=lambda outlook: not outlook.is_within_reach)
        )

    @cached_property
    def outlook_by_work_name(self) -> dict[str, GoalOutlook]:
        """
        For each step of an aim, the outlook of the aim due first of those within reach,
        else of all.
        """
        return {
            work_name: outlook
            for outlook in reversed(self.in_order_of_need)
            for work_name in outlook.aim.step_names
        }

    def next_steps_among(
        self, *, tasks: Iterable[AssessedTask]
    ) -> tuple[AssessedTask, ...]:
        """
        :param tasks: Tasks that are aimed at something.
        :return: They, those of aims within reach first and of these the aim due first,
            each aim's in the order of its steps.
        """
        return tuple(
            sorted(
                tasks, key=lambda task: self._step_place_of(work_name=task.work_name)
            )
        )

    def _step_place_of(self, *, work_name: str) -> tuple[bool, date, int]:
        """
        :param work_name: A piece of work that is aimed at something.
        :return: What puts it before another: whether its aim is out of reach, the last
            day of that, then its place in it.
        """
        outlook = self.outlook_by_work_name[work_name]
        return (
            not outlook.is_within_reach,
            outlook.aim.deadline,
            outlook.aim.step_names.index(work_name),
        )

    def _piece_named(self, *, work_name: str) -> AimedPiece:
        """
        :param work_name: A piece of work.
        :return: What is left of it.
        """
        if self._is_over(work_name=work_name):
            return AimedPiece(work_name=work_name, points=0)
        task = self._task_by_work_name.get(work_name)
        if task is not None and task.absence_reason is AbsenceReason.LAPSED:
            return AimedPiece(work_name=work_name, points=0)
        if task is not None:
            return AimedPiece(
                work_name=work_name,
                points=task.ledger_points,
                is_size_known=task.is_effort_known,
                is_ready=task.is_listable,
            )
        observed = self.knowledge.observations.work_by_name.get(work_name)
        if observed is None or not self._was_plan_read(work=observed.work):
            return AimedPiece(work_name=work_name, points=None)
        bucket = self.knowledge.size_bucket_of_observed(
            work=observed, policy=self.ledger.policy
        )
        return AimedPiece(
            work_name=work_name,
            points=(bucket or self.assumed_size_bucket).points,
            is_size_known=bucket is not None,
        )

    def _is_over(self, *, work_name: str) -> bool:
        """
        :param work_name: A piece of work.
        :return: Whether it needs nothing more from the owner; put-off work does.
        """
        if (
            work_name in self.knowledge.verdicts.by_work_name
            or work_name in self.knowledge.done_day_by_work_name
        ):
            return True
        correction = self.knowledge.correction_by_work_name.get(work_name)
        if correction is not None and correction.set_aside is not None:
            return correction.set_aside.reason is not SetAsideReason.DEFERRED
        end = self.knowledge.aims.certain_end_of(work_name=work_name)
        observed = self.knowledge.observations.work_by_name.get(work_name)
        return (
            end is not None
            and end.state is not SetAsideReason.DEFERRED
            and self._was_plan_read(work=observed.work)
        )

    def _was_plan_read(self, *, work: WorkReference) -> bool:
        """
        :param work: A piece of observed work.
        :return: Whether the last look read the plan holding it.
        """
        if not isinstance(work, ItemReference):
            return False
        source = self.knowledge.observations.source_by_name.get(
            work.notes_repository.full_name.casefold()
        )
        return source is not None and source.problem is None
