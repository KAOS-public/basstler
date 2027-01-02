"""
What the site publishes of the ranking of what to work on next: the file the hub reads
the ranking from, and the hub's panel showing it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from krrood.exceptions import DataclassException

import pydantic

from basstler.json_model import ValidatedJSONModel
from basstler.playbook.session_start import StepReport
from basstler.playbook.skill import SkillInvocation
from basstler.plan.work_classification import WorkKind
from basstler.plan_site.cards import (
    PlanItemAction,
    ItemCard,
    PromotionButton,
    ResolveAction,
    ResolveLabel,
)
from basstler.recommender.priority_policy import PriorityPolicy, SizeBucket
from basstler.recommender.work_ranker import (
    DayQueueBasis,
    QueueOfTheDay,
    RankedTask,
    RankedWork,
)
from basstler.recommender.work_task import (
    LinkedWork,
    OwnerStep,
    PlanItemTask,
    WaitingReason,
    WaitingWork,
    WorkTask,
)

# %% where a task is taken up


@dataclass(frozen=True, kw_only=True)
class TaskEntryPoint:
    """
    Where the owner takes one task up.
    """

    page_url: str
    """
    The page showing the task's work: its item's card on the site, or its issue.
    """

    @property
    def button_label(self) -> str | None:
        """
        What the task's button does, ``None`` for a task only its page takes up.
        """
        return None

    @property
    def invocation(self) -> SkillInvocation | None:
        """
        The skill run that starts or resolves the task's plan item, ``None`` for none.
        """
        return None

    @property
    def contribution_url(self) -> str | None:
        """
        The upstream's prefilled pull request form, ``None`` for a task opening none.
        """
        return None

    @staticmethod
    def on_item_card(
        *, task: PlanItemTask, card: ItemCard, card_url: str
    ) -> TaskEntryPoint:
        """
        :param task: A task on a plan item.
        :param card: The item's card on its plan's page.
        :param card_url: The card's address.
        :return: The card with what it offers; a task moving a pull request on
            resolves the item, whatever status the item records.
        """
        if task.opens_upstream_pull_request:
            return ContributionEntryPoint(page_url=card_url, button=card.promotion)
        if task.starts_new_work or isinstance(card.action, ResolveAction):
            return ActionEntryPoint(page_url=card_url, action=card.action)
        return ActionEntryPoint(
            page_url=card_url,
            action=ResolveAction(
                label=ResolveLabel.RESOLVE,
                plan_id=task.plan.id,
                item_identifier=task.item.identifier,
                difficulty=task.item.difficulty,
            ),
        )


@dataclass(frozen=True, kw_only=True)
class ActionEntryPoint(TaskEntryPoint):
    """
    A task taken up by the command of its item's card.
    """

    action: PlanItemAction
    """
    What starts or resolves the task's plan item.
    """

    @property
    def button_label(self) -> str:
        """
        :attr:`TaskEntryPoint.button_label`: the action's label.
        """
        return self.action.label

    @property
    def invocation(self) -> SkillInvocation:
        """
        :attr:`TaskEntryPoint.invocation`: the run the action offers.
        """
        return self.action.invocation


@dataclass(frozen=True, kw_only=True)
class ContributionEntryPoint(TaskEntryPoint):
    """
    A task taken up by the Contribute button of its item's card.
    """

    button: PromotionButton
    """
    The card's button opening the task's pull request upstream.
    """

    @property
    def button_label(self) -> str:
        """
        :attr:`TaskEntryPoint.button_label`: the button's label.
        """
        return self.button.label

    @property
    def contribution_url(self) -> str | None:
        """
        :attr:`TaskEntryPoint.contribution_url`: the button's address.
        """
        return self.button.url


# %% the published ranking


class RankingFinding(ValidatedJSONModel):
    """
    Something the owner should fix about a task for the policy to rank it well.
    """

    message: str
    """
    What is wrong.
    """

    correction: str
    """
    How to fix it, empty when nothing is suggested.
    """

    @classmethod
    def from_exception(cls, *, exception: DataclassException) -> RankingFinding:
        """
        :param exception: What the ranking found wrong with a task.
        :return: The finding as published.
        """
        return cls(
            message=exception.error_message(),
            correction=exception.suggest_correction(),
        )


class RecommendedTask(LinkedWork):
    """
    One task of the ranking, as the site publishes it.
    """

    rank: int
    """
    The task's place in the ranking, 1 for the task ranked first.
    """

    task_source_name: str
    """
    The name the policy's daily queue gives the task source that drew the task.
    """

    kind: WorkKind | None
    """
    What the task's work does to the code, ``None`` when nothing says.
    """

    actionable_because: str
    """
    Why the owner can act on the task now.
    """

    owner_step: OwnerStep
    """
    What the owner does next, in a few words.
    """

    starts_new_work: bool
    """
    Whether taking the task up starts work not yet underway: true for a plan item not
    started yet or an open issue, false for a stage of an open pull request.
    """

    was_reviewed: bool
    """
    Whether a review was already submitted on the task's work.
    """

    leverage: int
    """
    How many committed plan items wait on the task's work.
    """

    freed_item_count: int
    """
    How many of them cannot start yet, and can once the task's work lands.
    """

    size_bucket: SizeBucket | None
    """
    The policy's size bucket holding the task's work, ``None`` while it is not sized.
    """

    points: int
    """
    What the task counts towards the day's point budget.
    """

    pull_request_url: str | None
    """
    The page of the open pull request holding the task's work, ``None`` without one.
    """

    action_label: str | None
    """
    What the task's button does, as the item's card labels it; ``None`` without a
    command or a :attr:`contribution_url`.
    """

    command: str | None
    """
    The command that starts or resolves the task's plan item, ``None`` for a task no
    plan item holds.
    """

    findings: tuple[RankingFinding, ...]
    """
    What the owner should fix about the task for the policy to rank it well.
    """

    contribution_url: pydantic.HttpUrl | None = None
    """
    The upstream's prefilled pull request form, for a task that opens it.
    """

    @classmethod
    def from_ranked_task(
        cls, *, ranked: RankedTask, entry_point: TaskEntryPoint
    ) -> RecommendedTask:
        """
        :param ranked: A task at its place in the ranking.
        :param entry_point: Where the task is taken up.
        :return: The task as published.
        """
        invocation = entry_point.invocation
        return cls(
            repository=ranked.repository,
            title=ranked.title,
            page_url=entry_point.page_url,
            rank=ranked.rank,
            task_source_name=ranked.source_name,
            kind=ranked.kind,
            actionable_because=ranked.actionable_because,
            owner_step=ranked.owner_step,
            starts_new_work=ranked.starts_new_work,
            was_reviewed=ranked.was_reviewed,
            leverage=ranked.leverage,
            freed_item_count=ranked.freed_item_count,
            size_bucket=ranked.size_bucket,
            points=ranked.points,
            pull_request_url=ranked.pull_request_url,
            action_label=entry_point.button_label,
            command=None if invocation is None else invocation.command_line,
            contribution_url=entry_point.contribution_url,
            findings=tuple(
                RankingFinding.from_exception(exception=finding)
                for finding in ranked.findings
            ),
        )


class EmptyQueue(StrEnum):
    """
    What is said of a day's queue that holds no task.
    """

    NOTHING_NEEDS_YOU = "Nothing needs you right now."
    """
    The ranking holds no task at all.
    """

    NO_SLOT_FILLED = "Nothing of this day fills a slot of the daily queue."
    """
    Tasks are ranked, and the day takes none of them.
    """


class TakeUpWay(StrEnum):
    """
    How the owner can take a ranked task up now.
    """

    FINISH_OTHER_WORK = "finish-other-work"
    """
    Not yet: it starts new work while too many pull requests wait for review.
    """

    OPEN_PULL_REQUEST_UPSTREAM = "open-pull-request-upstream"
    """
    By its :attr:`RecommendedTask.contribution_url`.
    """

    RUN_COMMAND = "run-command"
    """
    By its :attr:`RecommendedTask.command`.
    """

    OPEN_PAGE = "open-page"
    """
    By its page, having neither.
    """


class OverLimitAdvice(StrEnum):
    """
    What is said of new work while too many pull requests wait for review.
    """

    FINISH_OR_PARK = "Finish or park one first"
    """
    What the owner does before starting it.
    """


class DayQueue(ValidatedJSONModel):
    """
    One choice of how to spend the day, and the tasks its queue holds.
    """

    basis: DayQueueBasis
    """
    What the day picks its tasks by.
    """

    label: str
    """
    The day's name among the days of its basis.
    """

    tasks: tuple[RecommendedTask, ...]
    """
    The day's tasks, in the order of the policy's slots.
    """

    @property
    def identifier(self) -> str:
        """
        The day among every published day, as the hub's choice of day names it.
        """
        return f"{self.basis}:{self.label}"

    @property
    def day_points(self) -> int:
        """
        What the day's tasks add up to.
        """
        return sum(task.points for task in self.tasks)


class Recommendations(ValidatedJSONModel):
    """
    The ranking of what to work on next across the hub's repositories, as the site
    publishes it.
    """

    built_at: datetime
    """
    When the site build ranked the work.
    """

    tasks: tuple[RecommendedTask, ...]
    """
    Every task the owner can act on now, first ranked first.
    """

    day_queues: tuple[DayQueue, ...]
    """
    The day's queue as each choice of day fills it, the diverse day first.
    """

    maximum_point_budget_for_the_day: int
    """
    The most points the policy lets the day's tasks add up to.
    """

    slots_without_source: tuple[str, ...]
    """
    Each task source name the policy gives slots that the ranking draws no tasks from.
    """

    waiting: tuple[WaitingWork, ...]
    """
    The work waiting on someone else or held by a blocker, which is never ranked.
    """

    awaiting_review_limit: int
    """
    The most of the owner's pull requests that may wait for review while new work
    starts.
    """

    default_policy_notice: str | None = None
    """
    What tells the owner that the default policy ranked the work and how to replace it,
    ``None`` when a policy of their own did.
    """

    @classmethod
    def from_ranked_work(
        cls,
        *,
        ranked_work: RankedWork,
        locate_entry_point: Callable[[WorkTask], TaskEntryPoint],
        policy: PriorityPolicy,
        built_at: datetime,
    ) -> Recommendations:
        """
        :param ranked_work: The ranking.
        :param locate_entry_point: Where a ranked task is taken up, given the task.
        :param policy: The policy the work was ranked by.
        :param built_at: When the site build ranked the work.
        :return: The ranking as published.
        """
        queue = ranked_work.diverse_day
        published = tuple(
            RecommendedTask.from_ranked_task(
                ranked=ranked,
                entry_point=locate_entry_point(ranked.root_persistent_entity),
            )
            for ranked in ranked_work.tasks
        )
        return cls(
            built_at=built_at,
            tasks=published,
            day_queues=tuple(
                cls.published_day(day=day, ranked_work=ranked_work, published=published)
                for day in ranked_work.day_queues
            ),
            maximum_point_budget_for_the_day=queue.maximum_point_budget_for_the_day,
            slots_without_source=queue.slots_without_source,
            waiting=ranked_work.waiting,
            awaiting_review_limit=policy.awaiting_review_limit,
            default_policy_notice=policy.default_policy_notice,
        )

    @staticmethod
    def published_day(
        *,
        day: QueueOfTheDay,
        ranked_work: RankedWork,
        published: tuple[RecommendedTask, ...],
    ) -> DayQueue:
        """
        :param day: One choice of day's queue.
        :param ranked_work: The ranking the queue was filled from.
        :param published: The ranking's tasks as published, in its order.
        :return: The day as published.
        """
        return DayQueue(
            basis=day.choice.basis,
            label=day.choice.label,
            tasks=tuple(
                published[ranked_work.tasks.index(ranked)] for ranked in day.tasks
            ),
        )

    @property
    def diverse_day(self) -> DayQueue:
        """
        The day that alternates focus areas, as
        :class:`~basstler.recommender.work_ranker.DiverseDay` fills it.
        """
        return next(
            day for day in self.day_queues if day.basis is DayQueueBasis.DIVERSE
        )

    @property
    def days_by_basis(self) -> dict[DayQueueBasis, tuple[DayQueue, ...]]:
        """
        :attr:`day_queues` grouped by what they pick their tasks by, in their order.
        """
        bases = dict.fromkeys(day.basis for day in self.day_queues)
        return {
            basis: tuple(day for day in self.day_queues if day.basis is basis)
            for basis in bases
        }

    @property
    def tasks_to_fix(self) -> tuple[RecommendedTask, ...]:
        """
        Each task of :attr:`tasks` that has a finding.
        """
        return tuple(task for task in self.tasks if task.findings)

    def take_up_way_of(self, *, task: RecommendedTask) -> TakeUpWay:
        """
        :param task: One of :attr:`tasks`.
        :return: How the owner can take it up now.
        """
        if task.starts_new_work and self.is_over_awaiting_review_limit:
            return TakeUpWay.FINISH_OTHER_WORK
        if task.contribution_url:
            return TakeUpWay.OPEN_PULL_REQUEST_UPSTREAM
        if task.command:
            return TakeUpWay.RUN_COMMAND
        return TakeUpWay.OPEN_PAGE

    @property
    def over_limit_reason(self) -> str:
        """
        Why new work waits while :attr:`is_over_awaiting_review_limit`.
        """
        count = self.awaiting_review_count
        waiting = "pull request waits" if count == 1 else "pull requests wait"
        policy = "the default" if self.default_policy_notice else "your"
        return (
            f"{count} {waiting} for review, more than the "
            f"{self.awaiting_review_limit} {policy} policy allows while new work starts"
        )

    def text_of(self, *, day: DayQueue) -> str:
        """
        :param day: One of :attr:`day_queues`.
        :return: The day's tasks for a terminal, in the order of the policy's slots,
            each with why it needs the owner and what takes it up, without any
            character that does not print.
        """
        lines = [
            f"Ranked {self.built_at:%Y-%m-%d %H:%M %Z}. Tasks for the day: "
            f"{len(day.tasks)}, {day.day_points} of "
            f"{self.maximum_point_budget_for_the_day} points."
        ]
        if self.default_policy_notice:
            lines.append(self.default_policy_notice)
        if not day.tasks:
            lines.append(
                EmptyQueue.NO_SLOT_FILLED
                if self.tasks
                else EmptyQueue.NOTHING_NEEDS_YOU
            )
        for position, task in enumerate(day.tasks, start=1):
            match self.take_up_way_of(task=task):
                case TakeUpWay.FINISH_OTHER_WORK:
                    action = (
                        f"{OverLimitAdvice.FINISH_OR_PARK}: {self.over_limit_reason}"
                    )
                case TakeUpWay.OPEN_PULL_REQUEST_UPSTREAM:
                    action = str(task.contribution_url)
                case TakeUpWay.RUN_COMMAND:
                    action = task.command
                case TakeUpWay.OPEN_PAGE:
                    action = task.page_url
            lines += [
                f"{position}. {task.title} ({task.repository})",
                f"   {task.actionable_because}",
                f"   {action}",
            ]
        if self.slots_without_source:
            lines.append(self.missing_sources_notice)
        return "\n".join(StepReport.printable(text=line) for line in lines)

    @property
    def missing_sources_notice(self) -> str:
        """
        What is said of :attr:`slots_without_source`.
        """
        return (
            "The policy gives slots to task sources the ranking does not have yet: "
            f"{', '.join(self.slots_without_source)}."
        )

    @property
    def held_by_blocker(self) -> tuple[WaitingWork, ...]:
        """
        Each plan item of :attr:`waiting` that only its blockers hold.
        """
        return tuple(
            work for work in self.waiting if work.reason is WaitingReason.BLOCKER
        )

    @property
    def waiting_on_others(self) -> tuple[WaitingWork, ...]:
        """
        The work of :attr:`waiting` that no blocker of its own holds.
        """
        return tuple(
            work for work in self.waiting if work.reason is not WaitingReason.BLOCKER
        )

    @property
    def awaiting_review_count(self) -> int:
        """
        How many plan items' pull requests of :attr:`waiting` wait for someone else's
        review, whoever opened them.
        """
        return sum(work.reason is WaitingReason.REVIEW for work in self.waiting)

    @property
    def is_over_awaiting_review_limit(self) -> bool:
        """
        Whether more pull requests wait for review than :attr:`awaiting_review_limit`
        allows, so new work waits until one is finished or parked.
        """
        return self.awaiting_review_count > self.awaiting_review_limit

    @property
    def tasks_by_kind(self) -> dict[WorkKind | None, tuple[RecommendedTask, ...]]:
        """
        :attr:`tasks` by kind, ``None`` for those of no kind, each kind where its first
        task ranks and its tasks first ranked first.
        """
        kinds = dict.fromkeys(task.kind for task in self.tasks)
        return {
            kind: tuple(task for task in self.tasks if task.kind == kind)
            for kind in kinds
        }


# %% the hub's panel


class RankingPanelAttribute(StrEnum):
    """
    The data attributes marking what the hub's ranking script reads and rewrites.
    """

    STATUS = "data-ranking-status"
    """
    On the text saying whether a newer ranking is ready or awaited.
    """

    REFRESH = "data-ranking-refresh"
    """
    On the button that waits for a newer ranking.
    """

    TAB = "data-hub-tab"
    """
    On a tab, naming the panel it shows.
    """

    TAB_PANEL = "data-hub-tab-panel"
    """
    On a tab's panel, naming it.
    """

    DAY_CHOICE = "data-day-choice"
    """
    On the menu choosing which day's queue Today shows.
    """

    DAY_QUEUE = "data-day-queue"
    """
    On one day's queue, naming the day as the menu does.
    """


class RankingAddressParameter(StrEnum):
    """
    The query parameters of the hub's address its ranking script sets.
    """

    BUILT_AT = "ranking"
    """
    The build time of the ranking asked for, so no cache answers with an older one.
    """


class RankingStorageKey(StrEnum):
    """
    What the hub's ranking script keeps in the browser between visits.
    """

    DAY_CHOICE = "basstler-hub-day-choice"
    """
    The day the owner last chose, by its :attr:`DayQueue.identifier`.
    """


class HubTab(StrEnum):
    """
    The hub's tabs, each named as its address's fragment selects it.
    """

    REPOSITORIES = "repositories"
    """
    A card per repository.
    """

    RECOMMENDED = "recommended"
    """
    Every ranked task by kind, the tasks to fix, the items held by a blocker and the
    work waiting on someone else.
    """


@dataclass(frozen=True, kw_only=True)
class RankingPanel:
    """
    The hub's view of the ranking: the day's tasks beside the repositories, the ranked
    list in a tab, and what keeps it current.
    """

    recommendations: Recommendations
    """
    The ranking as the build published it.
    """

    file_url: str
    """
    The address of the file the build wrote :attr:`recommendations` to.
    """

    recheck_after_period: timedelta = timedelta(seconds=15)
    """
    How long the page waits between reads of the file while it waits for a newer one.
    """

    longest_wait_time: timedelta = timedelta(minutes=10)
    """
    How long the page waits for a newer ranking before it says none came.
    """
