"""
What the owner can do now - start a plan item, move an open pull request on, take an
open issue - and the work that waits on someone else.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date
from enum import StrEnum
from typing import Annotated

from krrood.exceptions import DataclassException
from pydantic import AliasChoices, Field
from krrood.patterns.specificity_ranking import SpecificityRankedAlternative

from basstler.class_name import HyphenatedClassName
from basstler.class_property import classproperty
from basstler.github.constants import MergeableState
from basstler.github.issue import AuthoredIssue
from basstler.github.pull_request_state import PullRequestRecord
from basstler.github.repository import HasRepository, IssueReference, Repository
from basstler.github.stack_configuration import (
    CommittedStackConfiguration,
    StackSetting,
)
from basstler.github.states import CombinedCheckState
from basstler.github.wire_form import RepositoryFullName
from basstler.json_model import ValidatedJSONModel
from basstler.plan.dependencies import ItemReference
from basstler.plan.exceptions import UnknownManifestValue
from basstler.plan.model import ManifestKey
from basstler.plan.structure import Item, Plan
from basstler.plan.work_classification import WorkKind
from basstler.recommender.exceptions import ItemLacksRankingKey, ItemServesNoFocusArea
from basstler.recommender.priority_policy import (
    UNSET_LEFT_OUT,
    PolicySection,
    PriorityPolicy,
    SizeBucket,
)
from basstler.recommender.work_reference import WorkReference

# %% an open pull request's stage


class PullRequestStage(SpecificityRankedAlternative, ABC):
    """
    Something an open pull request needs from its owner.

    A pull request is at the stage whose guard holds for its record and that outranks
    every other such stage.
    """

    @classproperty
    @abstractmethod
    def owner_action(cls) -> str:
        """
        What the owner does at the stage, completing "needs you to".
        """

    @classproperty
    @abstractmethod
    def outranked_stage(cls) -> type[PullRequestStage] | None:
        """
        The stage this one is due right before, ``None`` for the stage due last.
        """

    @classproperty
    def specificity(cls) -> int:
        """
        One more than the stage this one outranks, so the stage due first wins.
        """
        outranked = cls.outranked_stage
        return 0 if outranked is None else outranked.specificity + 1

    @classproperty
    def takes_no_effort(cls) -> bool:
        """
        Whether the owner's action is one click that changes no code.
        """
        return False

    @classproperty
    def guard(cls) -> Callable[..., bool]:
        """
        :meth:`is_due_on`.
        """
        return cls.is_due_on

    @classmethod
    @abstractmethod
    def is_due_on(cls, *, record: PullRequestRecord) -> bool:
        """
        :param record: An open pull request.
        :return: Whether the pull request is at the stage.
        """


class NothingHoldsMerge(PullRequestStage, ABC):
    """
    The pull request merges into the default branch, not through an upstream one, and is
    out of draft with every review thread resolved and no reviewer asked for, so its
    checks decide what is left.
    """

    @classproperty
    @abstractmethod
    def check_state(cls) -> CombinedCheckState:
        """
        The verdict over the checks of a pull request at the stage.
        """

    @classmethod
    def is_due_on(cls, *, record: PullRequestRecord) -> bool:
        return (
            not record.draft
            and record.check_state is cls.check_state
            and record.unresolved_review_thread_count == 0
            and record.requested_reviewers == []
            and record.merges_into_default_branch is True
            and record.is_under_review_upstream is False
        )


class ReadyToMerge(NothingHoldsMerge):
    """
    The checks passed: only merging the pull request is left.
    """

    @classproperty
    def check_state(cls) -> CombinedCheckState:
        return CombinedCheckState.SUCCESS

    @classproperty
    def owner_action(cls) -> str:
        return "merge it"

    @classproperty
    def outranked_stage(cls) -> type[PullRequestStage] | None:
        return None

    @classproperty
    def takes_no_effort(cls) -> bool:
        """
        :attr:`PullRequestStage.takes_no_effort`: merging a ready pull request takes
        none.
        """
        return True


class ReadyButUntested(NothingHoldsMerge):
    """
    No check tested the pull request, so its owner is the one to test it.
    """

    @classproperty
    def check_state(cls) -> CombinedCheckState:
        return CombinedCheckState.NOT_REPORTED

    @classproperty
    def owner_action(cls) -> str:
        return "test it yourself and merge it, as no check tested it"

    @classproperty
    def outranked_stage(cls) -> type[PullRequestStage] | None:
        return ReadyToMerge

    @classmethod
    def is_due_on(cls, *, record: PullRequestRecord) -> bool:
        """
        :meth:`NothingHoldsMerge.is_due_on`, and GitHub does not hold the pull request
        until a review or check it requires.
        """
        return (
            super().is_due_on(record=record)
            and record.mergeable_state is not MergeableState.BLOCKED
        )


class DraftToReview(PullRequestStage):
    """
    The pull request is a draft, which it stays until its author has reviewed it.
    """

    @classproperty
    def owner_action(cls) -> str:
        return "review it yourself and mark it ready"

    @classproperty
    def outranked_stage(cls) -> type[PullRequestStage] | None:
        return ReadyButUntested

    @classmethod
    def is_due_on(cls, *, record: PullRequestRecord) -> bool:
        return record.draft


class ThreadsUnresolved(PullRequestStage):
    """
    A review thread on the pull request is unresolved.
    """

    @classproperty
    def owner_action(cls) -> str:
        return "answer its unresolved review threads"

    @classproperty
    def outranked_stage(cls) -> type[PullRequestStage] | None:
        return DraftToReview

    @classmethod
    def is_due_on(cls, *, record: PullRequestRecord) -> bool:
        return bool(record.unresolved_review_thread_count)


class ChecksFailed(PullRequestStage):
    """
    A check on the pull request's head failed.
    """

    @classproperty
    def owner_action(cls) -> str:
        return "fix its failing checks"

    @classproperty
    def outranked_stage(cls) -> type[PullRequestStage] | None:
        return ThreadsUnresolved

    @classmethod
    def is_due_on(cls, *, record: PullRequestRecord) -> bool:
        return record.check_state is not None and record.check_state.failed


class ConflictsWithBase(PullRequestStage):
    """
    The pull request cannot merge into its base as it is.
    """

    @classproperty
    def owner_action(cls) -> str:
        return "resolve its conflicts with its base"

    @classproperty
    def outranked_stage(cls) -> type[PullRequestStage] | None:
        return ChecksFailed

    @classmethod
    def is_due_on(cls, *, record: PullRequestRecord) -> bool:
        return record.conflicts_with_base(
            needs_resolution_label=CommittedStackConfiguration().values()[
                StackSetting.NEEDS_RESOLUTION_LABEL
            ]
        )


# %% tasks


class WorkStart(PolicySection):
    """
    How a piece of work is taken up.
    """

    url: str | None = None
    """
    The page to open, ``None`` without one.
    """

    command: str | None = None
    """
    The command to run, ``None`` without one.
    """

    text: str | None = None
    """
    What to do first, in one sentence, ``None`` when nothing says.
    """


class TaskKind(StrEnum):
    """
    What the owner does when they take a task up.
    """

    DECIDE = "decide"
    READ = "read"
    WRITE = "write"
    REVIEW = "review"
    EXPERIMENT = "experiment"
    BUILD = "build"
    ANSWER = "answer"

    @property
    def is_about_existing_work(self) -> bool:
        """
        Whether something that exists already is decided or reviewed.
        """
        return self in (TaskKind.DECIDE, TaskKind.REVIEW)

    @property
    def leaves_work_open(self) -> bool:
        """
        Whether doing it is one step of work that goes on after it.
        """
        return self in (
            TaskKind.DECIDE,
            TaskKind.READ,
            TaskKind.REVIEW,
            TaskKind.ANSWER,
        )


WrittenTaskKind = Annotated[
    TaskKind | None,
    Field(
        validation_alias=AliasChoices("task_kind", "kind"),
        serialization_alias="task_kind",
    ),
    UNSET_LEFT_OUT,
]
"""
A task's kind in a file or on a page, whose earlier versions called it only ``kind``.
"""


@dataclass(frozen=True, kw_only=True)
class WorkTask(HyphenatedClassName, ABC):
    """
    One thing the owner can do now.
    """

    leverage: int = field(default=0, kw_only=True)
    """
    How many committed plan items wait on the task's work, by depending on it or by a
    pull request stacked on its own, directly or through other items.
    """

    freed_item_count: int = field(default=0, kw_only=True)
    """
    How many of them cannot start yet, and can once the task's work lands.
    """

    @classproperty
    def source_name(cls) -> str:
        """
        The name a slot of the policy's daily queue gives the tasks of this class.
        """
        return cls.hyphenated_class_name(suffix="Task")

    @classproperty
    @abstractmethod
    def starts_new_work(cls) -> bool:
        """
        Whether the task begins work, rather than moving on work a pull request holds.
        """

    @classproperty
    def has_visible_end(cls) -> bool:
        """
        Whether a plan or GitHub shows when the work is over, so that the owner need not
        say it.
        """
        return True

    @property
    def task_kind(self) -> TaskKind:
        """
        What the owner does, building for the work of a plan or an issue.
        """
        return TaskKind.BUILD

    @property
    def works_unblocked(self) -> tuple[WorkReference, ...]:
        """
        The work the owner said waits until this is done, none for the work of a plan.
        """
        return ()

    @property
    def deadline(self) -> date | None:
        """
        The last day the task's work is of use, ``None`` when nothing says.
        """
        return None

    @property
    def minutes(self) -> int | None:
        """
        How long the task takes, ``None`` when nothing says.
        """
        return None

    @property
    def start(self) -> WorkStart:
        """
        How the owner begins, empty when nothing says.
        """
        return WorkStart()

    @property
    def takes_no_effort(self) -> bool:
        """
        Whether the task is one click that changes no code.
        """
        return False

    @property
    def was_reviewed(self) -> bool:
        """
        Whether a review was already submitted on the task's work.
        """
        return False

    @property
    def pull_request_url(self) -> str | None:
        """
        The page of the open pull request holding the task's work, ``None`` without one.
        """
        return None

    @property
    @abstractmethod
    def work_reference(self) -> WorkReference:
        """
        The work the task is about.
        """

    @property
    @abstractmethod
    def title(self) -> str:
        """
        What the task's work is, as its plan or its issue titles it.
        """

    @property
    @abstractmethod
    def kind(self) -> WorkKind | None:
        """
        What the task's work does to the code, ``None`` when nothing says.
        """

    @property
    def focus_area_names(self) -> tuple[str, ...]:
        """
        The focus areas the task's work serves, none when nothing says.
        """
        return ()

    @property
    @abstractmethod
    def actionable_because(self) -> str:
        """
        Why the owner can act on the task now.
        """

    @abstractmethod
    def size_bucket_in(self, *, policy: PriorityPolicy) -> SizeBucket | None:
        """
        :param policy: The policy whose size buckets the task falls in.
        :return: The bucket holding the task's work, ``None`` when nothing sizes it.
        """

    @abstractmethod
    def findings_in(self, *, policy: PriorityPolicy) -> tuple[DataclassException, ...]:
        """
        :param policy: The policy the task is ranked by.
        :return: What the owner should fix about the task for the policy to rank it
            well, each saying how.
        """


@dataclass(frozen=True, kw_only=True)
class RepositoryTask(WorkTask, HasRepository, ABC):
    """
    A task whose work the notes or the issues of one repository hold.
    """


@dataclass(frozen=True, kw_only=True)
class PlanItemTask(RepositoryTask, ABC):
    """
    A task on one plan item, which holds its live pull request state.
    """

    plan: Plan
    """
    The plan holding the item.
    """

    item: Item
    """
    The item to work on.
    """

    @property
    def work_reference(self) -> ItemReference:
        return ItemReference(
            notes_repository=self.repository,
            plan_id=self.plan.id,
            item_identifier=self.item.identifier,
        )

    @property
    def title(self) -> str:
        return self.item.title

    @property
    def kind(self) -> WorkKind | None:
        return self.item.kind

    @property
    def focus_area_names(self) -> tuple[str, ...]:
        """
        :attr:`WorkTask.focus_area_names`: the areas the item serves.
        """
        return tuple(self.item.focus)

    def size_bucket_in(self, *, policy: PriorityPolicy) -> SizeBucket | None:
        """
        :return: The bucket holding the lines the item's pull request changes; while
            those are unread, the bucket the item's own estimate names.
        """
        record = self.item.pull_request_record
        if record is None or record.changed_line_count is None:
            return policy.size_bucket_named(bucket_name=self.item.size_estimate)
        return policy.size_bucket_holding(changed_line_count=record.changed_line_count)

    def findings_in(self, *, policy: PriorityPolicy) -> tuple[DataclassException, ...]:
        """
        :return: Each focus area the item serves that the policy does not declare, or
            that it serves none, then a kind the item lacks, then a size it lacks or
            names no bucket with.
        """
        return (
            *policy.undeclared_focus_of_item(item=self.item),
            *self._focus_findings_in(policy=policy),
            *self._kind_findings(),
            *self._size_findings_in(policy=policy),
        )

    def _focus_findings_in(
        self, *, policy: PriorityPolicy
    ) -> tuple[ItemServesNoFocusArea, ...]:
        """
        :param policy: The policy declaring the focus areas.
        :return: A finding when the item serves no area while the policy declares some.
        """
        if self.item.focus or not policy.focus_areas:
            return ()
        return (
            ItemServesNoFocusArea(
                item_identifier=self.item.identifier,
                focus_area_names=policy.focus_area_names,
            ),
        )

    def _kind_findings(self) -> tuple[ItemLacksRankingKey, ...]:
        """
        :return: A finding when the item names no kind.
        """
        if self.item.kind is not None:
            return ()
        return (
            ItemLacksRankingKey(
                item_identifier=self.item.identifier,
                key=ManifestKey.KIND,
                accepted_values=tuple(WorkKind),
            ),
        )

    def _size_findings_in(
        self, *, policy: PriorityPolicy
    ) -> tuple[ItemLacksRankingKey | UnknownManifestValue, ...]:
        """
        :param policy: The policy whose size buckets size the item.
        :return: A finding when nothing sizes the item, or its estimate names no bucket.
        """
        if self.size_bucket_in(policy=policy) is not None:
            return ()
        estimate = self.item.size_estimate
        if estimate is not None:
            return (
                UnknownManifestValue(
                    key=ManifestKey.SIZE,
                    value=estimate,
                    item_identifier=self.item.identifier,
                ),
            )
        return (
            ItemLacksRankingKey(
                item_identifier=self.item.identifier,
                key=ManifestKey.SIZE,
                accepted_values=tuple(bucket.name for bucket in policy.size_buckets),
            ),
        )


@dataclass(frozen=True, kw_only=True)
class StartableItemTask(PlanItemTask):
    """
    Starting a plan item nothing holds back.
    """

    @classproperty
    def starts_new_work(cls) -> bool:
        return True

    @property
    def actionable_because(self) -> str:
        return "not started, and everything it depends on is ready to build on"


@dataclass(frozen=True, kw_only=True)
class PullRequestStageTask(PlanItemTask):
    """
    Moving a plan item's open pull request past the stage it needs its owner at.
    """

    stage: type[PullRequestStage]
    """
    What the pull request needs from its owner.
    """

    @classproperty
    def starts_new_work(cls) -> bool:
        return False

    @property
    def takes_no_effort(self) -> bool:
        """
        :meth:`WorkTask.takes_no_effort`, which the stage decides.
        """
        return self.stage.takes_no_effort

    @property
    def was_reviewed(self) -> bool:
        """
        :meth:`WorkTask.was_reviewed`, read from the pull request; reviews that were not
        read count as none.
        """
        return bool(self.item.pull_request_record.review_count)

    @property
    def pull_request_url(self) -> str | None:
        """
        :attr:`WorkTask.pull_request_url`: the item's pull request.
        """
        return self.item.pull_request_reference.url

    @property
    def actionable_because(self) -> str:
        return (
            f"pull request #{self.item.pull_request_number} needs you to "
            f"{self.stage.owner_action}"
        )


@dataclass(frozen=True, kw_only=True)
class IssueTask(RepositoryTask):
    """
    Taking an open issue that nobody else is assigned to, ranked as a bug.
    """

    issue: AuthoredIssue
    """
    The issue to take.
    """

    @classproperty
    def starts_new_work(cls) -> bool:
        return True

    @property
    def work_reference(self) -> IssueReference:
        return IssueReference(repository=self.repository, number=self.issue.number)

    @property
    def title(self) -> str:
        return self.issue.title

    @property
    def kind(self) -> WorkKind | None:
        return WorkKind.BUG

    @property
    def actionable_because(self) -> str:
        assigned = "assigned to you" if self.issue.assignees else "assigned to nobody"
        return (
            f"issue #{self.issue.number}, opened by {self.issue.author.login}, is "
            f"{assigned}"
        )

    def size_bucket_in(self, *, policy: PriorityPolicy) -> SizeBucket | None:
        return None

    def findings_in(self, *, policy: PriorityPolicy) -> tuple[DataclassException, ...]:
        return ()


# %% waiting work


class WaitingReason(StrEnum):
    """
    Whom or what work that is never ranked waits on.
    """

    CHECKS_RUNNING = "its checks are still running"
    """
    A pull request whose checks have not all reported yet.
    """

    REVIEW = "waits for someone else's review"
    """
    A pull request out of draft with nothing for its owner to fix or merge.
    """

    STACKED = "waits for the pull request it is stacked on to merge"
    """
    A pull request merging into another pull request's branch, with nothing for its
    owner to fix and no reviewer asked for.
    """

    UPSTREAM_UNREAD = "its upstream could not be read, so it may be under review there"
    """
    A fork's pull request that would need its owner if its upstream, which was not read,
    held no open one for it.
    """

    EXPERIMENT = "an experiment, kept open until its verdict"
    """
    An experiment's pull request, which is never merged.
    """

    ASSIGNEE = "someone else is assigned to it"
    """
    An issue assigned to accounts other than the owner's.
    """

    HANDED_OVER = "waits on work handed over to someone else"
    """
    An item not started whose dependency someone else continues and has not finished.
    """

    BLOCKER = "held by a blocker"
    """
    A blocked item whose dependencies, if any, are ready; what it waits for can be the
    owner's own decision.
    """

    @classmethod
    def from_item(cls, *, item: Item) -> WaitingReason:
        """
        :param item: A plan item whose open pull request is at no
            :class:`PullRequestStage`.
        :return: What its pull request waits on.
        """
        if item.is_experiment:
            return cls.EXPERIMENT
        return cls.from_pull_request(record=item.pull_request_record)

    @classmethod
    def from_pull_request(cls, *, record: PullRequestRecord) -> WaitingReason:
        """
        :param record: An open pull request at no :class:`PullRequestStage`.
        :return: What it waits on.
        """
        if record.check_state in (
            CombinedCheckState.PENDING,
            CombinedCheckState.EXPECTED,
        ):
            return cls.CHECKS_RUNNING
        if (
            record.merges_into_default_branch is False
            and not record.requested_reviewers
        ):
            return cls.STACKED
        if (
            record.is_under_review_upstream is None
            and PullRequestStage.most_applicable(
                record=replace(record, is_listed_upstream=False)
            )
            is not None
        ):
            return cls.UPSTREAM_UNREAD
        return cls.REVIEW


class LinkedWork(ValidatedJSONModel):
    """
    Work of one repository, with the page that shows it.
    """

    repository: Annotated[Repository, RepositoryFullName()]
    """
    The repository whose notes or issues hold the work.
    """

    title: str
    """
    What the work is, as its plan item or its issue titles it.
    """

    page_url: str
    """
    The page showing the work: a plan item's card, a pull request or an issue.
    """


class WaitingWork(LinkedWork):
    """
    Work that waits on someone else or is held by a blocker, which is shown and never
    queued.
    """

    reason: WaitingReason
    """
    Whom or what it waits on.
    """

    blockers: tuple[str, ...] = ()
    """
    What the item's blockers say, where :attr:`reason` is :attr:`WaitingReason.BLOCKER`.
    """
