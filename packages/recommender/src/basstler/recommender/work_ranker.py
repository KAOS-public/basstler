"""
Ranks what the owner can do now across repositories by the priority policy, and fills
the day's queue from the ranking.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Self

from krrood.exceptions import DataclassException
from krrood.patterns.interface import Interface
from krrood.patterns.role import Role

from basstler.class_property import classproperty
from basstler.plan.work_classification import WorkKind
from basstler.recommender.exceptions import TaskExceedsPointBudgetOfTheDay
from basstler.recommender.priority_policy import (
    PriorityPolicy,
    SizeBucket,
    TaskSourceSlotsOfTheDay,
    WeeklyTarget,
)
from basstler.recommender.task_source import (
    IssueSource,
    PullRequestStageSource,
    RepositoryWork,
    StartableItemSource,
    TaskSource,
)
from basstler.recommender.work_task import WaitingWork, WorkTask

# %% a ranked task


@dataclass(frozen=True, order=True, kw_only=True)
class RankingCriteria:
    """
    What one task is ranked by, the criterion compared first leading: of two tasks, the
    one whose criteria compare smaller ranks first.
    """

    takes_effort: bool
    """
    Whether the task is more than one click, which ranks it after every task that is
    not.
    """

    kind_position: int
    """
    Where the task's kind stands in the policy's kind order, past its end for a task of
    no kind.
    """

    starts_new_work: bool
    """
    Whether the task begins work, which ranks it after moving an open pull request on.
    """

    never_reviewed: bool
    """
    Whether no review was submitted on the task's work yet, which ranks it after work a
    review already went into.
    """

    negated_leverage: int
    """
    The task's leverage negated, so the task more items wait on compares smaller.
    """

    size_position: int
    """
    Where the task's size bucket stands among the policy's, past their end for a task
    nothing sizes.
    """


@dataclass(eq=False, kw_only=True)
class JudgedTask(Role[WorkTask]):
    """
    A task as the policy judges it, before it is ranked among the others.
    """

    size_bucket: SizeBucket | None
    """
    The policy's bucket holding the task's work, ``None`` when nothing sizes it.
    """

    findings: tuple[DataclassException, ...]
    """
    What the owner should fix about the task for the policy to rank it well.
    """

    @classmethod
    def judged_by(cls, *, policy: PriorityPolicy, task: WorkTask) -> JudgedTask:
        """
        :param policy: The policy to judge by.
        :param task: Something the owner can do now.
        :return: The task with its size bucket and findings, one of them a size above
            the day's whole point budget.
        """
        judged = cls(
            associated_object=task,
            size_bucket=task.size_bucket_in(policy=policy),
            findings=task.findings_in(policy=policy),
        )
        budget = policy.daily_queue.maximum_point_budget_for_the_day
        if judged.points > budget:
            judged.findings += (
                TaskExceedsPointBudgetOfTheDay(
                    points=judged.points, maximum_point_budget_for_the_day=budget
                ),
            )
        return judged

    @property
    def points(self) -> int:
        """
        What the task counts towards a budget: its bucket's points, none for a task that
        takes no effort or is not sized.
        """
        if self.associated_object.takes_no_effort or self.size_bucket is None:
            return 0
        return self.size_bucket.points


class DayCandidate(Interface):
    """
    A task as a day's queue sees it when it picks the tasks it holds.
    """

    @property
    @abstractmethod
    def work_name(self) -> str:
        """
        The name the task's work keeps while its title changes.
        """

    @property
    @abstractmethod
    def source_name(self) -> str:
        """
        The name the policy's slots give the source that drew the task.
        """

    @property
    @abstractmethod
    def points(self) -> int:
        """
        What the task counts towards the day's point budget.
        """

    @property
    @abstractmethod
    def kind(self) -> WorkKind | None:
        """
        What the task's work does to the code, ``None`` when nothing says.
        """

    @property
    @abstractmethod
    def focus_area_names(self) -> tuple[str, ...]:
        """
        The focus areas the task's work serves.
        """

    @abstractmethod
    def is_stacked_on_any_of(self, *, tasks: Iterable[Self]) -> bool:
        """
        :param tasks: Other tasks.
        :return: Whether the task's pull request is stacked on that of one of them,
            directly or through others.
        """


@dataclass(eq=False, kw_only=True)
class RankedTask(Role[JudgedTask], DayCandidate):
    """
    A judged task at its place in the ranking.
    """

    rank: int
    """
    The task's place in the ranking, 1 for the task ranked first.
    """

    @property
    def work_name(self) -> str:
        return self.associated_object.work_name

    @property
    def source_name(self) -> str:
        return self.associated_object.source_name

    @property
    def points(self) -> int:
        return self.associated_object.points

    @property
    def kind(self) -> WorkKind | None:
        return self.associated_object.kind

    @property
    def focus_area_names(self) -> tuple[str, ...]:
        return self.associated_object.focus_area_names

    def is_stacked_on_any_of(self, *, tasks: Iterable[RankedTask]) -> bool:
        return not self.base_pull_requests.isdisjoint(
            task.pull_request for task in tasks
        )


# %% the day's choices


class DayQueueBasis(StrEnum):
    """
    What a day's queue picks its tasks by.
    """

    DIVERSE = "diverse"
    """
    Every task, alternating focus areas.
    """

    FOCUS_AREA = "focus area"
    """
    Only the tasks serving one focus area.
    """

    KIND = "kind"
    """
    Only the tasks of one kind.
    """


@dataclass(frozen=True, kw_only=True)
class DayQueueChoice(ABC):
    """
    One way the owner may want to spend a day: which tasks its queue admits and which of
    them it takes next.
    """

    @classproperty
    @abstractmethod
    def basis(cls) -> DayQueueBasis:
        """
        What the day picks its tasks by.
        """

    @property
    @abstractmethod
    def label(self) -> str:
        """
        The day's name among the choices of its basis.
        """

    def admits(self, *, ranked: DayCandidate) -> bool:
        """
        :param ranked: A ranked task.
        :return: Whether the day may hold it.
        """
        return True

    def next_task[Task: DayCandidate](
        self, *, fitting: list[Task], queue: QueueOfTheDay[Task]
    ) -> Task:
        """
        :param fitting: The tasks the day admits that fit it, first ranked first.
        :param queue: The day's queue so far.
        :return: The one of them to add next.
        """
        return fitting[0]


@dataclass(frozen=True, kw_only=True)
class DiverseDay(DayQueueChoice):
    """
    A day alternating focus areas, each next task from the area furthest below its share
    of the day; a task serving no area counts as an area of its own.
    """

    weekly_targets: tuple[WeeklyTarget, ...]
    """
    The least shares of a week's points the policy gives focus areas; the areas without
    one split what the targets leave.
    """

    @classproperty
    def basis(cls) -> DayQueueBasis:
        return DayQueueBasis.DIVERSE

    @classproperty
    def label(cls) -> str:
        return "Diverse"

    def next_task[Task: DayCandidate](
        self, *, fitting: list[Task], queue: QueueOfTheDay[Task]
    ) -> Task:
        """
        :return: The first ranked of the fitting tasks of the area furthest below its
            share once the day holds one task more; the higher ranked area wins a tie.
        """
        first_of_area: dict[str | None, Task] = {}
        for ranked in fitting:
            first_of_area.setdefault(self.first_focus_area_of(ranked=ranked), ranked)
        shares = self.shares_among(areas=tuple(first_of_area))
        counts = Counter(
            self.first_focus_area_of(ranked=ranked) for ranked in queue.tasks
        )
        day_length = len(queue.tasks) + 1
        furthest_below = max(
            first_of_area,
            key=lambda area: shares[area] * day_length - counts[area],
        )
        return first_of_area[furthest_below]

    @staticmethod
    def first_focus_area_of(*, ranked: DayCandidate) -> str | None:
        """
        :param ranked: A ranked task.
        :return: The first focus area its work serves, ``None`` when it serves none.
        """
        return next(iter(ranked.focus_area_names), None)

    def shares_among(self, *, areas: tuple[str | None, ...]) -> dict[str | None, float]:
        """
        :param areas: The areas the next task may come from.
        :return: Each area's share of the day among them, the shares adding up to one.
        """
        targets = {
            target.focus_area_name: target.least_point_share_of_the_week
            for target in self.weekly_targets
        }
        without_target = [area for area in areas if area not in targets]
        left_over = max(0.0, 1 - sum(targets.values()))
        weights = {
            area: targets.get(area, left_over / max(1, len(without_target)))
            for area in areas
        }
        total = sum(weights.values())
        if total == 0:
            return dict.fromkeys(areas, 1 / len(areas))
        return {area: weight / total for area, weight in weights.items()}


@dataclass(frozen=True, kw_only=True)
class DayOfOneFocusArea(DayQueueChoice):
    """
    A day spent on one focus area.
    """

    focus_area_name: str
    """
    The area, by the name the policy declares it under.
    """

    @classproperty
    def basis(cls) -> DayQueueBasis:
        return DayQueueBasis.FOCUS_AREA

    @property
    def label(self) -> str:
        return self.focus_area_name

    def admits(self, *, ranked: DayCandidate) -> bool:
        """
        :meth:`DayQueueChoice.admits`: a task serving the day's focus area.
        """
        return self.focus_area_name in ranked.focus_area_names


@dataclass(frozen=True, kw_only=True)
class DayOfOneKind(DayQueueChoice):
    """
    A day spent on one kind of work.
    """

    kind: WorkKind
    """
    The kind the day's tasks are of.
    """

    @classproperty
    def basis(cls) -> DayQueueBasis:
        return DayQueueBasis.KIND

    @property
    def label(self) -> str:
        return self.kind.value

    def admits(self, *, ranked: DayCandidate) -> bool:
        """
        :meth:`DayQueueChoice.admits`: a task of the day's kind.
        """
        return ranked.kind is self.kind


# %% the day's queue


@dataclass(kw_only=True)
class QueueOfTheDay[Task: DayCandidate]:
    """
    The tasks of one day as one choice picks them, taken from the highest ranked of each
    task source the policy gives slots.
    """

    choice: DayQueueChoice
    """
    How the day picks its tasks.
    """

    maximum_point_budget_for_the_day: int
    """
    The most points the day's tasks add up to, unless one task alone counts more.
    """

    slots_without_source: tuple[str, ...] = ()
    """
    Each task source name the policy gives slots that the ranking draws no tasks from.
    """

    tasks: list[Task] = field(default_factory=list)
    """
    The day's tasks, ordered by the policy's slots and, within one source, as the choice
    took them.
    """

    @property
    def day_points(self) -> int:
        """
        What the day's tasks add up to.
        """
        return sum(ranked.points for ranked in self.tasks)

    def has_room_for(self, *, ranked: Task) -> bool:
        """
        :param ranked: A task not in the queue.
        :return: Whether the task fits the points left; the first task of the day
            always does, so a task above the whole budget takes a day by itself.
        """
        return (
            not self.tasks
            or self.day_points + ranked.points <= self.maximum_point_budget_for_the_day
        )

    def fill(
        self, *, slot: TaskSourceSlotsOfTheDay, ranked_tasks: Iterable[Task]
    ) -> None:
        """
        Add the tasks of one source the choice admits and takes that fit the day, one
        per slot.

        :param slot: The source and how many slots of the day it fills.
        :param ranked_tasks: Every task, first ranked first.
        """
        ranked_tasks = tuple(ranked_tasks)
        candidates = [
            ranked
            for ranked in ranked_tasks
            if ranked.source_name == slot.task_source_name
            and self.choice.admits(ranked=ranked)
        ]
        while self.count_of(slot=slot) < slot.slot_count:
            untaken = [ranked for ranked in ranked_tasks if ranked not in self.tasks]
            fitting = [
                ranked
                for ranked in candidates
                if self.has_room_for(ranked=ranked)
                and not ranked.is_stacked_on_any_of(tasks=untaken)
            ]
            if not fitting:
                return
            taken = self.choice.next_task(fitting=fitting, queue=self)
            self.tasks.append(taken)
            candidates.remove(taken)

    def count_of(self, *, slot: TaskSourceSlotsOfTheDay) -> int:
        """
        :param slot: A task source's slots of the day.
        :return: How many of the day's tasks that source drew.
        """
        return sum(ranked.source_name == slot.task_source_name for ranked in self.tasks)


# %% the ranking


@dataclass(frozen=True, kw_only=True)
class RankedWork:
    """
    What to work on next across repositories, and what waits.
    """

    tasks: tuple[RankedTask, ...]
    """
    Every task the owner can act on now, first ranked first.
    """

    waiting: tuple[WaitingWork, ...]
    """
    The work that waits on someone else or is held by a blocker, which is never ranked.
    """

    day_queues: tuple[QueueOfTheDay[RankedTask], ...]
    """
    The day's queue as each of :attr:`WorkRanker.day_choices` fills it, in their order.
    """

    @property
    def diverse_day(self) -> QueueOfTheDay[RankedTask]:
        """
        The day's queue as the :class:`DiverseDay` fills it.
        """
        return next(
            day for day in self.day_queues if day.choice.basis is DayQueueBasis.DIVERSE
        )


@dataclass(frozen=True, kw_only=True)
class WorkRanker:
    """
    Orders tasks by the policy: a task that takes no effort first, then the kind order,
    an open pull request before new work, reviewed work before unreviewed, the higher
    leverage, the smaller size. A stacked pull request follows those under it.
    """

    policy: PriorityPolicy
    """
    The rules the ranking follows.
    """

    sources: tuple[TaskSource, ...] = field(
        default_factory=lambda: (
            PullRequestStageSource(),
            StartableItemSource(),
            IssueSource(),
        )
    )
    """
    The sources tasks are drawn from; equally ranked tasks keep the sources' order.
    """

    def rank(self, *, repositories: Iterable[RepositoryWork]) -> RankedWork:
        """
        :param repositories: Each repository's work; equally ranked tasks keep the
            repositories' order.
        :return: Their tasks ranked, their waiting work and the day's queue.
        """
        repositories = tuple(repositories)
        judged = sorted(
            (
                JudgedTask.judged_by(policy=self.policy, task=task)
                for work in repositories
                for source in self.sources
                for task in source.tasks_in(work=work)
            ),
            key=lambda judged: self.criteria_of(judged=judged),
        )
        tasks = tuple(
            RankedTask(associated_object=task, rank=rank)
            for rank, task in enumerate(self.move_bases_first(judged=judged), start=1)
        )
        waiting = tuple(
            waiting_work
            for work in repositories
            for source in self.sources
            for waiting_work in source.waiting_work_in(work=work)
        )
        return RankedWork(
            tasks=tasks, waiting=waiting, day_queues=self.day_queues_from(tasks=tasks)
        )

    @property
    def day_choices(self) -> tuple[DayQueueChoice, ...]:
        """
        The ways the owner may spend the day, in the order the owner is offered them.
        """
        return (
            DiverseDay(weekly_targets=self.policy.weekly_targets),
            *(
                DayOfOneFocusArea(focus_area_name=area.name)
                for area in self.policy.focus_areas
            ),
            *(DayOfOneKind(kind=kind) for kind in self.policy.kind_order),
        )

    def day_queues_from(
        self, *, tasks: tuple[RankedTask, ...]
    ) -> tuple[QueueOfTheDay[RankedTask], ...]:
        """
        :param tasks: Every task, first ranked first.
        :return: The day's queue of each of :attr:`day_choices`, each slot of the policy
            filled in the policy's order.
        """
        daily_queue = self.policy.daily_queue
        drawn_names = {source.task_source_name for source in self.sources}
        slots_without_source = tuple(
            slot.task_source_name
            for slot in daily_queue.slots
            if slot.task_source_name not in drawn_names
        )
        queues = tuple(
            QueueOfTheDay(
                choice=choice,
                maximum_point_budget_for_the_day=daily_queue.maximum_point_budget_for_the_day,
                slots_without_source=slots_without_source,
            )
            for choice in self.day_choices
        )
        for queue in queues:
            for slot in daily_queue.slots:
                queue.fill(slot=slot, ranked_tasks=tasks)
        return queues

    @staticmethod
    def move_bases_first(*, judged: list[JudgedTask]) -> list[JudgedTask]:
        """
        :param judged: Every task, as the policy orders them.
        :return: The same order, with each task on a pull request under a stacked one
            moved ahead of it.
        """
        ordered: dict[JudgedTask, None] = {}
        placed: set[JudgedTask] = set()

        def place(task: JudgedTask) -> None:
            """
            :param task: A task to append, after those under its pull request.
            """
            if task in placed:
                return
            placed.add(task)
            for base in judged:
                if base.pull_request in task.base_pull_requests:
                    place(base)
            ordered[task] = None

        for task in judged:
            place(task)
        return list(ordered)

    def criteria_of(self, *, judged: JudgedTask) -> RankingCriteria:
        """
        :param judged: A task with the size bucket the policy puts it in.
        :return: What the policy ranks it by.
        """
        kind_order = self.policy.kind_order
        size_buckets = self.policy.size_buckets
        return RankingCriteria(
            takes_effort=not judged.takes_no_effort,
            kind_position=(
                len(kind_order)
                if judged.kind is None
                else kind_order.index(judged.kind)
            ),
            starts_new_work=judged.starts_new_work,
            never_reviewed=not judged.was_reviewed,
            negated_leverage=-judged.leverage,
            size_position=(
                len(size_buckets)
                if judged.size_bucket is None
                else size_buckets.index(judged.size_bucket)
            ),
        )
