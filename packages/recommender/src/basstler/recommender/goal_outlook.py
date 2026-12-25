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
from basstler.recommender.exceptions import (
    GoalFitsPlannedPaceOnly,
    GoalNoLongerFits,
    GoalPiecesNotFound,
    GoalWaitsForOtherWork,
)
from basstler.recommender.goals import Goal, GoalFit, GoalState, WorkResult
from basstler.recommender.priority_policy import SizeBucket
from basstler.recommender.private_inputs import SetAsideReason
from basstler.recommender.weekly_ledger import WeeklyLedger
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

    @classmethod
    def from_goal(cls, *, goal: Goal) -> Aim:
        """
        :param goal: A goal.
        :return: What it wants.
        """
        return cls(
            title=goal.title,
            focus_area_name=goal.focus_area_name,
            deadline=goal.deadline,
            reserve_days=goal.reserve_days,
            result=goal.result,
            work_names=goal.work_names,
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
            goal=None,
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

    focus_area_name: str | None
    """
    The area, ``None`` for work serving none.
    """

    counted_days: int = 28
    """
    The last days whose log says how much of the area's work really gets done.
    """

    least_logged_working_days: int = 5
    """
    The fewest working days the log has to cover before it says so.
    """

    @property
    def planned(self) -> float:
        """
        The points a day the week plans for the area: its least share, else its most
        share, else what the other areas' least shares leave, all when that is nothing.
        """
        week_points = (
            self.ledger.least_points_of(area_name=self.focus_area_name)
            or self.ledger.most_points_of(area_name=self.focus_area_name)
            or self.ledger.planned_points_of_the_week
            - sum(
                self.ledger.least_points_of(area_name=target.focus_area_name)
                for target in self.ledger.policy.weekly_targets
            )
            or self.ledger.planned_points_of_the_week
        )
        return week_points / self.ledger.rhythm.working_days_per_week

    @property
    def measured(self) -> float | None:
        """
        The points a day the area really took lately, ``None`` while the log covers too
        few working days to say.
        """
        yesterday = self.ledger.day - timedelta(days=1)
        first_logged = min(
            (work.day for work in self.ledger.work_done), default=self.ledger.day
        )
        first_day = max(
            first_logged, self.ledger.day - timedelta(days=self.counted_days)
        )
        working_days = self.ledger.rhythm.count_working_days(
            after=first_day - timedelta(days=1), until=yesterday
        )
        if working_days < self.least_logged_working_days:
            return None
        points = self.ledger.points_by_area(first_day=first_day, last_day=yesterday)
        return points[self.focus_area_name] / working_days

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
    The open points of the area's aims that are due before it, which come first.
    """

    ledger: WeeklyLedger
    """
    The shares and the work done, up to the day it is looked at.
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
        How many open pieces count as the middle size because nothing sizes them.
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
        return AreaPace(ledger=self.ledger, focus_area_name=self.aim.focus_area_name)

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

    @property
    def fits(self) -> GoalFit | None:
        """
        Whether the open work fits the working days left: tight when only at the planned
        pace and not at the real one, ``None`` when pieces were not found.
        """
        if self.slack_days < 0 and self.open_points > 0:
            return GoalFit.NO
        if self.not_found_count > 0:
            return None
        points = self.points_due_earlier + self.open_points
        if (
            self.pace.measured is not None
            and self.open_points > 0
            and self.pace.measured * self.working_days_left < points
        ):
            return GoalFit.TIGHT
        return GoalFit.YES

    def findings(self) -> Iterator[DataclassException]:
        """
        :return: That it does not fit or only barely does, that nothing of it can start,
            and that pieces were not found.
        """
        if self.fits is GoalFit.NO:
            yield GoalNoLongerFits(
                title=self.aim.title,
                deadline=self.aim.deadline,
                open_points=self.open_points,
                points_that_fit=max(
                    0,
                    int(self.working_days_left * self.pace.planned)
                    - self.points_due_earlier,
                ),
            )
        if self.fits is GoalFit.TIGHT:
            yield GoalFitsPlannedPaceOnly(
                title=self.aim.title,
                deadline=self.aim.deadline,
                planned_pace=self.pace.planned,
                real_pace=self.pace.measured,
            )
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

    @classmethod
    def from_assessed(
        cls,
        *,
        knowledge: OwnerKnowledge,
        tasks: Iterable[AssessedTask],
        ledger: WeeklyLedger,
        longest_lead_days: int = 14,
    ) -> GoalReview:
        """
        :param knowledge: What the owner's private inputs say.
        :param tasks: Everything the owner can do now.
        :param ledger: The shares and the work done, up to the day.
        :param longest_lead_days: How many days ahead the last day to start an idea with
            a deadline is close enough to aim at it.
        :return: The review, in which such ideas are aimed.
        """
        last_close_day = ledger.day + timedelta(days=longest_lead_days)
        return cls(
            knowledge=knowledge,
            tasks=tuple(
                replace(task, state=WorkState.AIMED)
                if (start_by := cls._last_day_to_start_idea(task=task, ledger=ledger))
                is not None
                and start_by <= last_close_day
                else task
                for task in tasks
            ),
            ledger=ledger,
        )

    @staticmethod
    def _last_day_to_start_idea(
        *, task: AssessedTask, ledger: WeeklyLedger
    ) -> date | None:
        """
        :param task: A task.
        :param ledger: The shares and the work done, up to the day.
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
        pace = AreaPace(ledger=ledger, focus_area_name=task.focus_area_name)
        return pace.last_day_to_start(
            working_days=ceil(
                round(task.ledger_points / (pace.measured or pace.planned), 6)
            ),
            deadline=deadline,
        )

    @cached_property
    def _assumed_size_bucket(self) -> SizeBucket:
        """
        What work counts as that nothing sizes: the same as an unsized task, the
        policy's middle bucket without any task.
        """
        buckets = self.ledger.policy.size_buckets
        return next(
            (task.assumed_size_bucket for task in self.tasks),
            buckets[len(buckets) // 2],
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
        The outlook of each active goal and each piece aimed at by itself, the earliest deadline
        first.
        """
        aims = (
            *(
                Aim.from_goal(goal=goal)
                for goal in self.knowledge.goals.goals
                if goal.state is GoalState.ACTIVE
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
                if outlook.aim.focus_area_name == aim.focus_area_name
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
                )
            )
        return tuple(outlooks)

    @cached_property
    def outlook_by_work_name(self) -> dict[str, GoalOutlook]:
        """
        For each piece of work aimed at, the outlook of the aim with the least slack.
        """
        most_slack_first = sorted(
            self.outlooks, key=lambda outlook: outlook.slack_days, reverse=True
        )
        return {
            work_name: outlook
            for outlook in most_slack_first
            for work_name in outlook.aim.work_names
        }

    def next_steps_among(
        self, *, tasks: Iterable[AssessedTask]
    ) -> tuple[AssessedTask, ...]:
        """
        :param tasks: Tasks that are aimed at something.
        :return: They, those of the aim with the least slack first, each aim's in the
            order it names its work.
        """
        return tuple(
            sorted(
                tasks, key=lambda task: self._step_place_of(work_name=task.work_name)
            )
        )

    def _step_place_of(self, *, work_name: str) -> tuple[int, int]:
        """
        :param work_name: A piece of work that is aimed at something.
        :return: What puts it before another: the slack of its aim, then its place in it.
        """
        outlook = self.outlook_by_work_name[work_name]
        return outlook.slack_days, outlook.aim.work_names.index(work_name)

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
        bucket = self._size_bucket_named_for(
            work_name=work_name, planned_name=observed.size
        )
        return AimedPiece(
            work_name=work_name,
            points=(bucket or self._assumed_size_bucket).points,
            is_size_known=bucket is not None,
        )

    def _is_over(self, *, work_name: str) -> bool:
        """
        :param work_name: A piece of work.
        :return: Whether it needs nothing more from the owner; put-off work does.
        """
        if (
            work_name in self.knowledge.verdicts.by_work_name
            or work_name in self.knowledge.work_log.last_day_by_work_name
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

    def _size_bucket_named_for(
        self, *, work_name: str, planned_name: str | None
    ) -> SizeBucket | None:
        """
        :param work_name: A piece of work that is no task yet.
        :param planned_name: The size its plan names, ``None`` without one.
        :return: The bucket the owner's correction or else the plan puts it in.
        """
        correction = self.knowledge.correction_by_work_name.get(work_name)
        corrected_name = None if correction is None else correction.size_bucket_name
        return self.ledger.policy.size_bucket_named(
            bucket_name=corrected_name or planned_name
        )
