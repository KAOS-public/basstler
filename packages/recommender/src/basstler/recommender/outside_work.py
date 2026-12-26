"""
Work of repositories no ranking covers, as another look at them wrote it down.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from typing import Annotated

import pydantic
from krrood.exceptions import DataclassException
from pydantic import AfterValidator, ConfigDict, Field

from basstler.plan.work_classification import WorkKind
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.noted_work import NotedLength
from basstler.recommender.page_documents import LinkKind, PageLink
from basstler.recommender.priority_policy import (
    NamedPolicyEntry,
    PriorityPolicy,
    SizeBucket,
)
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitJudgement,
    HasWorkReference,
    PrivateInputs,
)
from basstler.recommender.work_reference import WorkReference
from basstler.recommender.work_task import TaskKind, WorkStart, WorkTask

# %% the work


class OutsideWorkState(StrEnum):
    """
    How far work outside the ranking is, and whose turn it is.
    """

    IDEA = "idea"
    HALF_FINISHED = "half_finished"
    WAITING = "waiting"
    """
    Something else has to happen first.
    """

    FINISHED = "finished"
    HANDED_OVER = "handed_over"
    PUT_OFF = "put_off"

    @property
    def is_owners_turn(self) -> bool:
        """
        Whether the owner can take the work up.
        """
        return self in (OutsideWorkState.IDEA, OutsideWorkState.HALF_FINISHED)


class OutsideWork(
    NamedPolicyEntry, HasWorkReference, config=ConfigDict(extra="ignore")
):
    """
    One piece of work outside the ranking.
    """

    title: str
    """
    What it is.
    """

    task_kind: TaskKind
    """
    What the owner does.
    """

    focus_area_name: Annotated[str, Field(alias="area")]
    """
    The policy's focus area it counts for.
    """

    state: OutsideWorkState
    """
    How far it is.
    """

    is_ready: Annotated[bool, Field(alias="ready")] = True
    """
    Whether nothing it builds on is missing.
    """

    size_bucket_name: Annotated[str | None, Field(alias="size")] = None
    """
    The policy's size bucket it falls in, ``None`` when nothing says.
    """

    minutes: pydantic.PositiveInt | None = None
    """
    How long the owner needs, ``None`` when unknown.
    """

    links: tuple[PageLink, ...] = ()
    """
    Where to see it, its own page first.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.work_name

    @property
    def is_owners_turn(self) -> bool:
        """
        Whether the owner can take it up now.
        """
        return self.is_ready and self.state.is_owners_turn

    @property
    def pull_request_urls(self) -> frozenset[str]:
        """
        The page of each of its pull requests, in lower case.
        """
        return frozenset(
            link.url.lower()
            for link in self.links
            if link.kind is LinkKind.PULL_REQUEST
        )


class OutsideWorks(
    PrivateInputs,
    config=ConfigDict(title=PrivateInputFile.OUTSIDE_WORK.name, extra="ignore"),
):
    """
    Every piece of work outside the ranking, also what is not the owner's turn.
    """

    items: Annotated[
        tuple[OutsideWork, ...], AfterValidator(NamedPolicyEntry.refuse_repeated_names)
    ] = ()
    """
    Each piece of it once.
    """

    @cached_property
    def by_work_name(self) -> dict[str, OutsideWork]:
        """
        Each piece of it by its name in lower case.
        """
        return {work.work_name: work for work in self.items}

    @property
    def pull_request_urls(self) -> frozenset[str]:
        """
        Every pull request it names, in lower case.
        """
        return frozenset().union(*(work.pull_request_urls for work in self.items))


# %% what waits for the owner


class OutsideWait(
    NamedPolicyEntry, HasWorkReference, config=ConfigDict(extra="ignore")
):
    """
    What one piece of work outside the ranking needs of the owner.
    """

    needed_answer: Annotated[str, Field(alias="what")]
    """
    What they are to do, in words.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.work_name


class OutsideWaits(
    PrivateInputs,
    config=ConfigDict(title=PrivateInputFile.OUTSIDE_WAITS.name, extra="ignore"),
):
    """
    The work outside the ranking that goes on once the owner did something.
    """

    waits: Annotated[
        tuple[OutsideWait, ...],
        AfterValidator(NamedPolicyEntry.refuse_repeated_names),
        Field(alias="waiting_for_owner"),
    ] = ()
    """
    What each piece of it needs.
    """


# %% whom it helps


class OutsideBenefitJudgement(BenefitJudgement, config=ConfigDict(extra="ignore")):
    """
    How much one piece of work outside the ranking helps one beneficiary.
    """

    @property
    def may_rank(self) -> bool:
        """
        Whether readers agreed on such judgements often enough to order work by them.
        """
        return self.beneficiary in (Beneficiary.PHD, Beneficiary.TOOLS)


class OutsideBenefits(
    PrivateInputs,
    config=ConfigDict(
        title=PrivateInputFile.OUTSIDE_WORK_BENEFITS.name, extra="ignore"
    ),
):
    """
    The benefits judged of work outside the ranking.
    """

    judgements: Annotated[
        tuple[OutsideBenefitJudgement, ...],
        AfterValidator(NamedPolicyEntry.refuse_repeated_names),
    ] = ()
    """
    At most one judgement of a piece of work for a beneficiary.
    """

    @property
    def ranking(self) -> tuple[OutsideBenefitJudgement, ...]:
        """
        Those that order work.
        """
        return tuple(judged for judged in self.judgements if judged.may_rank)

    def only_shown_of(self, *, work_name: str) -> tuple[OutsideBenefitJudgement, ...]:
        """
        :param work_name: A piece of work, its name in lower case.
        :return: Its judgements that order nothing.
        """
        return tuple(
            judged
            for judged in self.judgements
            if judged.work_name == work_name and not judged.may_rank
        )


# %% the task


@dataclass(frozen=True, kw_only=True)
class OutsideWorkTask(WorkTask):
    """
    Taking up a piece of work outside the ranking.
    """

    work: OutsideWork
    """
    The work.
    """

    needed_answer: str | None = None
    """
    :attr:`OutsideWait.needed_answer`, ``None`` when nothing says.
    """

    has_visible_end: bool = False
    """
    :attr:`WorkTask.has_visible_end`, as far as the last look could read its page.
    """

    @property
    def starts_new_work(self) -> bool:
        """
        :attr:`WorkTask.starts_new_work`: whether nobody began it.
        """
        return self.work.state is OutsideWorkState.IDEA

    @property
    def task_kind(self) -> TaskKind:
        """
        :attr:`WorkTask.task_kind`, as the file says.
        """
        return self.work.task_kind

    @property
    def minutes(self) -> int | None:
        """
        :attr:`WorkTask.minutes`, as the file says.
        """
        return self.work.minutes

    @property
    def start(self) -> WorkStart:
        """
        :attr:`WorkTask.start`: what is needed of the owner, on its own page.
        """
        page = next(iter(self.work.links), None)
        return WorkStart(
            url=None if page is None else page.url, text=self.needed_answer
        )

    @property
    def work_reference(self) -> WorkReference:
        return self.work.work

    @property
    def title(self) -> str:
        return self.work.title

    @property
    def kind(self) -> WorkKind | None:
        return None

    @property
    def focus_area_names(self) -> tuple[str, ...]:
        """
        :attr:`WorkTask.focus_area_names`: its one area.
        """
        return (self.work.focus_area_name,)

    @property
    def actionable_because(self) -> str:
        return "another look at its repository found it ready"

    def size_bucket_in(self, *, policy: PriorityPolicy) -> SizeBucket | None:
        """
        :return: A bucket of the points its minutes count, else the one named for it.
        """
        if self.work.minutes is not None:
            points = self.work.minutes / 60 * NotedLength.HOUR.points
            return SizeBucket(
                name=f"{self.work.minutes} minutes", points=max(round(points), 1)
            )
        bucket = policy.size_bucket_named(bucket_name=self.work.size_bucket_name)
        if bucket is None or self.work.task_kind is not TaskKind.REVIEW:
            return bucket
        return bucket.for_review()

    def findings_in(self, *, policy: PriorityPolicy) -> tuple[DataclassException, ...]:
        return ()
