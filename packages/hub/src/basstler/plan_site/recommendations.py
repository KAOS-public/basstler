"""
What the site publishes of the ranking of what to work on next: the file the hub reads
the ranking from, and the hub's panel showing it.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Self

import pydantic
from pydantic import Json, TypeAdapter

from basstler.json_model import ValidatedJSONModel
from basstler.github.repository import Repository
from basstler.github.repository_mentions import RepositoryMentions
from basstler.plan.model import ItemStatus
from basstler.plan.work_classification import HasWorkKind, WorkKind
from basstler.plan_site.cards import (
    ItemCard,
    ResolveAction,
    ResolveLabel,
)
from basstler.plan_site.exceptions import CardWithoutOffer, RankingFileUnreadable
from basstler.recommender.offers import (
    CommandOffer,
    ContributeOffer,
    HeldBackOffer,
    OpenPageOffer,
    WorkOffer,
    WrittenOffer,
)
from basstler.recommender.day_list import (
    AwaitingReview,
    DayFinding,
    DayList,
    DayTask,
    TaskReason,
)
from basstler.recommender.day_refill import DayRefill
from basstler.recommender.priority_policy import PriorityPolicy, SizeBucket
from basstler.recommender.ranking_finding import RankingFinding
from basstler.recommender.ranking_origin import RankingOrigin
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
from basstler.text_file import TextFile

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

    offer: WorkOffer | None = None
    """
    What its item's card offers, ``None`` for a task only its page takes up.
    """

    @classmethod
    def on_item_card(
        cls, *, task: PlanItemTask, card: ItemCard, card_url: str
    ) -> TaskEntryPoint:
        """
        :param task: A task on a plan item.
        :param card: The item's card on its plan's page.
        :param card_url: The card's address.
        :return: The card with what it offers; a task moving a pull request on
            resolves the item, whatever status the item records.
        :raises CardWithoutOffer: If the card offers nothing for the task.
        """
        if task.opens_upstream_pull_request:
            offer = card.promotion
        elif task.starts_new_work or isinstance(card.action, ResolveAction):
            offer = card.action
        else:
            offer = ResolveAction(
                label=ResolveLabel.RESOLVE,
                plan_id=task.plan.id,
                item_identifier=task.item.identifier,
                difficulty=task.item.difficulty,
            )
        if offer is None:
            raise CardWithoutOffer(card_url=card_url)
        return cls(page_url=card_url, offer=offer)


# %% the published ranking


class RecommendedTask(HasWorkKind, LinkedWork):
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

    work: str
    """
    The name the work keeps while its title changes: ``owner/repo:plan/item`` or, for an
    issue, ``owner/repo#12``.
    """

    focus_areas: tuple[str, ...]
    """
    The areas the work serves.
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
        offer = entry_point.offer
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
            action_label=offer.label if offer else None,
            command=offer.command_line if offer else None,
            findings=RankingFinding.every_finding_of(ranked=ranked),
            work=ranked.work_name,
            focus_areas=ranked.focus_area_names,
            contribution_url=offer.url if offer else None,
        )

    def repositories_named(
        self, *, offer: WrittenOffer, known: tuple[Repository, ...]
    ) -> tuple[Repository, ...]:
        """
        :param offer: What takes the task up now.
        :param known: The repositories named by their bare name too.
        :return: The repository holding the work, then each other one the task's texts
            name.
        """
        texts = (
            self.title,
            self.actionable_because,
            self.pull_request_url,
            offer.command,
            offer.url,
        )
        mentions = RepositoryMentions(
            text="\n".join(text for text in texts if text), known=known
        )
        return tuple(dict.fromkeys((self.repository, *mentions.repositories)))

    def day_task(self, *, offer: WorkOffer, known: tuple[Repository, ...]) -> DayTask:
        """
        :param offer: What takes the task up now.
        :param known: The repositories the task's texts name by their bare name too.
        :return: The task on a day's list.
        """
        written = offer.written
        reason = TaskReason(text=self.actionable_because, url=self.pull_request_url)
        return DayTask(
            work=self.work,
            title=self.title,
            repositories=self.repositories_named(offer=written, known=known),
            focus_areas=self.focus_areas,
            kind=self.kind,
            owner_step=self.owner_step,
            state=ItemStatus.NOT_STARTED
            if self.starts_new_work
            else ItemStatus.IN_PROGRESS,
            size=self.size_bucket.name if self.size_bucket else None,
            points=self.points if self.size_bucket else None,
            reasons=(reason,),
            offer=written,
            page_url=self.page_url,
            pull_request_url=self.pull_request_url,
        )

    @property
    def offer(self) -> WorkOffer:
        """
        What takes the task up: the upstream's form, else its command, else its page.
        """
        if self.contribution_url:
            return ContributeOffer(form_url=str(self.contribution_url))
        if self.command:
            return CommandOffer(
                label=self.action_label or self.command, command=self.command
            )
        return OpenPageOffer(page_url=self.page_url)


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


class DatedRanking(ValidatedJSONModel):
    """
    What a ranking of any release says: when it was made.
    """

    built_at: datetime
    """
    When the site build ranked the work.
    """

    @classmethod
    def from_published_file(cls, *, content: bytes | str | None) -> Self | None:
        """
        :param content: What a site answered when asked for its ranking, ``None`` when it
            gave no answer.
        :return: What the answer says, ``None`` when it is no ranking.
        """
        if not TypeAdapter(Json[cls]).validator.isinstance_python(content):
            return None
        return cls.from_json(data=json.loads(content))


class OutdatedRanking(DatedRanking):
    """
    What a ranking of a release older than :attr:`Recommendations.origin` says.
    """

    origin: None = None
    """
    Nothing: a ranking saying for whom it was made is none of such a release.
    """


class Recommendations(DatedRanking):
    """
    The ranking of what to work on next across the hub's repositories, as the site
    publishes it.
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

    origin: RankingOrigin | None = None
    """
    For whom and from what the work was ranked, ``None`` in the file of a release that
    did not say.
    """

    refill: DayRefill | None = None
    """
    What the diverse day is filled again from, ``None`` in the file of a release that
    did not publish it.
    """

    @classmethod
    def from_published_file(cls, *, content: bytes | str | None) -> Self | None:
        """
        :meth:`DatedRanking.from_published_file`, ``None`` also for an older release's
        ranking that lacks the diverse day or what was read for it.
        """
        ranking = super().from_published_file(content=content)
        if ranking is None or DayQueueBasis.DIVERSE not in ranking.days_by_basis:
            return None
        return None if ranking.origin is None else ranking

    @classmethod
    def from_file(cls, *, path: Path) -> Recommendations:
        """
        :param path: A file a site build wrote its ranking to.
        :return: The ranking.
        :raises RankingFileUnreadable: If it holds none this release reads.
        """
        content = TextFile(path=path).read()
        ranking = cls.from_published_file(content=content)
        if ranking is not None:
            return ranking
        dated = OutdatedRanking.from_published_file(content=content)
        raise RankingFileUnreadable(
            path=path, built_at=None if dated is None else dated.built_at
        )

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
        day: QueueOfTheDay[RankedTask],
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

    def offer_of(self, *, task: RecommendedTask) -> WorkOffer:
        """
        :param task: One of :attr:`tasks`.
        :return: What takes it up now: nothing for new work while too many pull requests
            wait for review.
        """
        if task.starts_new_work and self.is_over_awaiting_review_limit:
            return HeldBackOffer(reason=self.over_limit_reason)
        return task.offer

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
        :return: :attr:`DayList.text` of that day.
        """
        return self.day_list_of(day=day).text

    def day_list_of(self, *, day: DayQueue, next_task_count: int = 10) -> DayList:
        """
        :param day: One of :attr:`day_queues`.
        :param next_task_count: The most tasks listed after the day's own.
        :return: The day on its own, for a reader without the ranking.
        """
        following = [task for task in self.tasks if task not in day.tasks]
        next_tasks = tuple(following[:next_task_count])
        return DayList(
            ranked_at=self.built_at,
            origin=self.origin,
            point_budget=self.maximum_point_budget_for_the_day,
            tasks=self.day_tasks_of(tasks=day.tasks),
            next_tasks=self.day_tasks_of(tasks=next_tasks),
            awaiting_review=AwaitingReview(
                count=self.awaiting_review_count, limit=self.awaiting_review_limit
            ),
            waiting_count=len(self.waiting),
            findings=self.day_findings_of(listed=(*day.tasks, *next_tasks)),
            policy_notice=self.default_policy_notice,
        )

    def day_tasks_of(
        self, *, tasks: tuple[RecommendedTask, ...]
    ) -> tuple[DayTask, ...]:
        """
        :param tasks: Some of the ranked tasks.
        :return: Each as a day's list writes it, with what takes it up now.
        """
        return tuple(
            task.day_task(
                offer=self.offer_of(task=task), known=self.origin.ranked_repositories
            )
            for task in tasks
        )

    def day_findings_of(
        self, *, listed: tuple[RecommendedTask, ...]
    ) -> tuple[DayFinding, ...]:
        """
        :param listed: The tasks a day lists.
        :return: What is wrong with them, then with the policy.
        """
        found = tuple(
            DayFinding(
                message=finding.message, correction=finding.correction, work=task.work
            )
            for task in listed
            for finding in task.findings
        )
        if not self.slots_without_source:
            return found
        return (
            *found,
            DayFinding(message=self.missing_sources_notice, correction="", work=None),
        )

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
