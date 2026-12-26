"""
Work no plan holds - a decision to take, something to read, write, review or try - as
the owner's private folder lists it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Annotated

import pydantic
from krrood.exceptions import DataclassException
from pydantic import AfterValidator, ConfigDict, Field

from basstler.class_property import classproperty
from basstler.plan.work_classification import WorkKind
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.priority_policy import (
    NamedPolicyEntry,
    PolicySection,
    PriorityPolicy,
    SizeBucket,
)
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitJudgement,
    BenefitSize,
    CalendarDayText,
    EvidenceBasis,
    PrivateInputs,
)
from basstler.recommender.text_to_owner import TextToOwner
from basstler.recommender.work_reference import (
    ExtraWorkReference,
    WorkNamedInFile,
    WorkReference,
)
from basstler.recommender.work_task import TaskKind, WorkStart, WorkTask

# %% the file


class ExtraWorkBenefit(PolicySection):
    """
    How much a piece of extra work helps one beneficiary.
    """

    size: BenefitSize
    """
    How much it helps.
    """

    counter_argument: TextToOwner
    """
    The best reason it may not be worth doing.
    """

    basis: EvidenceBasis | None = None
    """
    What the judgement rests on, ``None`` for :attr:`ExtraWork.basis`.
    """

    reason: TextToOwner | None = None
    """
    Why it helps that much, ``None`` for :attr:`ExtraWork.why`.
    """

    solved_problem_ids: tuple[str, ...] = ()
    """
    :attr:`~basstler.recommender.private_inputs.BenefitJudgement.solved_problem_ids`.
    """


class ExtraWork(NamedPolicyEntry):
    """
    One piece of work no plan holds.
    """

    identifier: Annotated[str, Field(alias="id")]
    """
    Its name among the extra work.
    """

    title: str
    """
    What the work is.
    """

    focus_area_name: Annotated[str, Field(alias="area")]
    """
    The policy's focus area it counts for.
    """

    task_kind: Annotated[TaskKind, Field(alias="kind")]
    """
    What the owner does.
    """

    effort_points: pydantic.NonNegativeInt
    """
    What it counts towards a day and a week, 0 for a minute's answer.
    """

    why: TextToOwner
    """
    Why it is worth doing, in one sentence.
    """

    basis: EvidenceBasis
    """
    What :attr:`why` rests on.
    """

    benefits: dict[Beneficiary, ExtraWorkBenefit]
    """
    How much it helps each beneficiary judged; one that is missing is unknown.
    """

    minutes: pydantic.PositiveInt | None = None
    """
    How long it takes, ``None`` when unknown.
    """

    start: WorkStart = WorkStart()
    """
    How to begin.
    """

    deadline: Annotated[date | None, CalendarDayText()] = None
    """
    The last day it is of use to have done it, ``None`` without one.
    """

    until: Annotated[date | None, CalendarDayText()] = None
    """
    The last day it is listed, ``None`` when it never lapses.
    """

    unblocks: tuple[WorkNamedInFile, ...] = ()
    """
    The work that waits until this is done.
    """

    needed_by: WorkNamedInFile | None = None
    """
    The work something is read for just before it begins, ``None`` when nobody said or
    nothing is read.
    """

    summary_url: str | None = None
    """
    The page with the prepared summary of what is read, ``None`` until it is made.
    """

    summary_minutes: pydantic.PositiveInt = 6
    """
    How long reading that summary takes.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.identifier

    @property
    def reference(self) -> ExtraWorkReference:
        """
        The work as every private input names it.
        """
        return ExtraWorkReference(identifier=self.identifier)

    def has_lapsed_on(self, *, day: date) -> bool:
        """
        :param day: A day.
        :return: Whether the last day it is listed is over.
        """
        return self.until is not None and self.until < day

    @classmethod
    def next_step_under(cls, *, policy: PriorityPolicy) -> ExtraWork | None:
        """
        :param policy: The owner's policy.
        :return: The decision on what to do next, for a day no other work is left for,
            in the area the policy sets a least share of, else in its first; ``None``
            when it declares no area.
        """
        area_names = policy.focus_area_names
        if policy.leading_target is not None:
            area_names = (policy.leading_target.focus_area_name,)
        if not area_names:
            return None
        return cls(
            identifier="next-step",
            title="Decide on one small next step",
            focus_area_name=area_names[0],
            task_kind=TaskKind.DECIDE,
            effort_points=0,
            why="No work that is ready and known to help is left for today.",
            basis=EvidenceBasis.MEASURED,
            benefits={},
            start=WorkStart(
                text="Say in one sentence what it is. Ten minutes of work is enough."
            ),
        )

    @property
    def judgements(self) -> tuple[BenefitJudgement, ...]:
        """
        :attr:`benefits` as judgements of the work.
        """
        return tuple(
            BenefitJudgement(
                work=self.reference,
                beneficiary=beneficiary,
                size=benefit.size,
                basis=benefit.basis or self.basis,
                reason=benefit.reason or self.why,
                counter_argument=benefit.counter_argument,
                solved_problem_ids=benefit.solved_problem_ids,
            )
            for beneficiary, benefit in self.benefits.items()
        )


class ExtraWorks(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.EXTRA_WORK.name)
):
    """
    The work no plan holds.
    """

    works: Annotated[
        tuple[ExtraWork, ...], AfterValidator(NamedPolicyEntry.refuse_repeated_names)
    ] = ()
    """
    Each piece of it once.
    """

    @property
    def tasks(self) -> tuple[ExtraWorkTask, ...]:
        """
        Doing each piece of it.
        """
        return tuple(ExtraWorkTask(extra=extra) for extra in self.works)


# %% the task


@dataclass(frozen=True, kw_only=True)
class ExtraWorkTask(WorkTask):
    """
    Doing a piece of extra work.
    """

    extra: ExtraWork
    """
    The work.
    """

    @classproperty
    def starts_new_work(cls) -> bool:
        return True

    @classproperty
    def has_visible_end(cls) -> bool:
        """
        :attr:`WorkTask.has_visible_end`: no page shows it, whatever kind of work it is.
        """
        return False

    @property
    def task_kind(self) -> TaskKind:
        """
        :attr:`WorkTask.task_kind`, as the file says.
        """
        return self.extra.task_kind

    @property
    def works_unblocked(self) -> tuple[WorkReference, ...]:
        """
        :attr:`WorkTask.works_unblocked`, as the file says.
        """
        return self.extra.unblocks

    @property
    def takes_no_effort(self) -> bool:
        """
        :attr:`WorkTask.takes_no_effort`: whether it counts no points.
        """
        return self.extra.effort_points == 0

    @property
    def work_reference(self) -> ExtraWorkReference:
        return self.extra.reference

    @property
    def title(self) -> str:
        return self.extra.title

    @property
    def kind(self) -> WorkKind | None:
        return None

    @property
    def focus_area_names(self) -> tuple[str, ...]:
        """
        :attr:`WorkTask.focus_area_names`: its one area.
        """
        return (self.extra.focus_area_name,)

    @property
    def deadline(self) -> date | None:
        """
        :attr:`WorkTask.deadline`, as the file says.
        """
        return self.extra.deadline

    @property
    def minutes(self) -> int | None:
        """
        :attr:`WorkTask.minutes`, as the file says.
        """
        return self.extra.minutes

    @property
    def start(self) -> WorkStart:
        """
        :attr:`WorkTask.start`, as the file says, with the summary of something to read
        where one is made.
        """
        if self.extra.summary_url is None:
            return self.extra.start
        return WorkStart(
            url=self.extra.summary_url,
            text=f"Read the summary ({self.extra.summary_minutes} minutes).",
        )

    @property
    def actionable_because(self) -> str:
        return "you wrote it down as work no plan holds"

    def size_bucket_in(self, *, policy: PriorityPolicy) -> SizeBucket | None:
        """
        :return: A bucket of its own points, whatever the policy's are.
        """
        points = self.extra.effort_points
        if points == 0:
            return None
        return SizeBucket(name=f"{points} points", points=points)

    def findings_in(self, *, policy: PriorityPolicy) -> tuple[DataclassException, ...]:
        return ()
