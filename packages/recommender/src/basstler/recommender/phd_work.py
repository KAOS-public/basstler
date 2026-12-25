"""
Which work the owner's PhD takes, each piece with every reason it counts.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property
from itertools import chain

from basstler.recommender.commitments import Verdicts
from basstler.recommender.extra_work import ExtraWork, ExtraWorks
from basstler.recommender.goals import Goal, GoalState
from basstler.recommender.phd_problem import (
    PhdDuty,
    PhdProblem,
    ServedPart,
    ServedParts,
)
from basstler.recommender.private_inputs import (
    Corrections,
    EvidenceBasis,
    SetAsideReason,
)
from basstler.recommender.work_reference import WorkReferenceText
from basstler.recommender.work_state import WorkAims

# %% the reasons


@dataclass(frozen=True, kw_only=True)
class PhdReason(ABC):
    """
    One reason a piece of work counts for the PhD.
    """

    @property
    @abstractmethod
    def basis(self) -> EvidenceBasis:
        """
        What the reason rests on.
        """

    @property
    def needs_its_first_step(self) -> bool:
        """
        Whether the step directly before the work counts for the PhD too.
        """
        return False

    @abstractmethod
    def plain_text(self, *, problem: PhdProblem) -> str:
        """
        :param problem: The problem the PhD solves.
        :return: The reason, as the owner reads it.
        """


@dataclass(frozen=True, kw_only=True)
class ServesQuestion(PhdReason):
    """
    The work helps to answer a question of the problem.
    """

    served: ServedPart
    """
    What it does for which part.
    """

    @property
    def basis(self) -> EvidenceBasis:
        return self.served.basis

    @property
    def needs_its_first_step(self) -> bool:
        """
        :attr:`PhdReason.needs_its_first_step`: a question stays open without it.
        """
        return True

    def plain_text(self, *, problem: PhdProblem) -> str:
        part = problem.part_by_identifier.get(self.served.part)
        if part is None:
            return f"It serves your PhD. {self.served.reason}"
        return (
            f"It serves this question of your PhD: \u201c{part.question}\u201d "
            f"{self.served.reason}"
        )


@dataclass(frozen=True, kw_only=True)
class IsDuty(PhdReason):
    """
    Every PhD takes such work, whatever its problem is.
    """

    duty: PhdDuty
    """
    The work and why it is needed.
    """

    @property
    def basis(self) -> EvidenceBasis:
        return EvidenceBasis.OPINION

    @property
    def needs_its_first_step(self) -> bool:
        """
        :attr:`PhdReason.needs_its_first_step`: a duty has to be done.
        """
        return True

    def plain_text(self, *, problem: PhdProblem) -> str:
        return f"Your PhD needs it whatever its problem is. {self.duty.reason}"


@dataclass(frozen=True, kw_only=True)
class BelongsToGoal(PhdReason):
    """
    A goal of the PhD takes the work.
    """

    goal: Goal
    """
    The goal.
    """

    @property
    def basis(self) -> EvidenceBasis:
        return EvidenceBasis.MEASURED

    @property
    def needs_its_first_step(self) -> bool:
        """
        :attr:`PhdReason.needs_its_first_step`: once the owner goes after the goal.
        """
        return self.goal.state is GoalState.ACTIVE

    def plain_text(self, *, problem: PhdProblem) -> str:
        return f"It belongs to \u201c{self.goal.title}\u201d, a goal of your PhD."


@dataclass(frozen=True, kw_only=True)
class WrittenDownForPhd(PhdReason):
    """
    The owner wrote it down as work of the PhD that no plan holds.
    """

    extra: ExtraWork
    """
    The work.
    """

    @property
    def basis(self) -> EvidenceBasis:
        return EvidenceBasis.MEASURED

    def plain_text(self, *, problem: PhdProblem) -> str:
        return "It is written down as work of your PhD."


@dataclass(frozen=True, kw_only=True)
class NeededFirst(PhdReason):
    """
    The next step of the PhD cannot begin before it.
    """

    waiting_name: str
    """
    The name of the work that waits for it.
    """

    waiting_title: str
    """
    What that work is.
    """

    @property
    def basis(self) -> EvidenceBasis:
        return EvidenceBasis.MEASURED

    def plain_text(self, *, problem: PhdProblem) -> str:
        return f"Your PhD needs it first for \u201c{self.waiting_title}\u201d."


# %% the work


@dataclass(frozen=True, kw_only=True)
class PhdWork:
    """
    All work of the PhD, by what the owner's private inputs say.
    """

    phd_area_name: str | None
    """
    The PhD's focus area, ``None`` when the policy leaves it open.
    """

    served_parts: ServedParts
    """
    What serves the problem, and the PhD's duties.
    """

    aims: WorkAims
    """
    The goals, and what was seen of the work.
    """

    extra_work: ExtraWorks
    """
    The work no plan holds.
    """

    corrections: Corrections
    """
    The titles the owner gave work, and what they set aside.
    """

    verdicts: Verdicts
    """
    The work they closed with what they learned.
    """

    @cached_property
    def reasons_by_work_name(self) -> dict[str, tuple[PhdReason, ...]]:
        """
        Every reason of each piece of work, that it is needed first last; by the work's
        :attr:`~basstler.recommender.private_inputs.HasWorkReference.work_name`.
        """
        reasons: defaultdict[str, tuple[PhdReason, ...]] = defaultdict(tuple)
        for work_name, reason in self._own_reasons():
            reasons[work_name] += (reason,)
        needed_first: dict[str, NeededFirst] = {}
        for waiting_name, own_reasons in reasons.items():
            if (
                waiting_name in self._closed_names
                or waiting_name in self._begun_names
                or not any(reason.needs_its_first_step for reason in own_reasons)
            ):
                continue
            reason = NeededFirst(
                waiting_name=waiting_name,
                waiting_title=self._title_by_name.get(waiting_name, waiting_name),
            )
            for needed_name in self._names_waited_for.get(waiting_name, ()):
                needed_first.setdefault(needed_name, reason)
        for work_name, reason in needed_first.items():
            reasons[work_name] += (reason,)
        return dict(reasons)

    @cached_property
    def _begun_names(self) -> frozenset[str]:
        """
        The work with an open pull request, which waits for nothing any more.
        """
        return frozenset(
            observed.work_name
            for observed in self.aims.observations.works
            if observed.has_open_pull_request
        )

    def _own_reasons(self) -> Iterator[tuple[str, PhdReason]]:
        """
        :return: The name of each piece of work with a reason that needs no other work.
        """
        for served in self.served_parts.works:
            yield served.work_name, ServesQuestion(served=served)
        for duty in self.served_parts.duties:
            yield duty.work_name, IsDuty(duty=duty)
        for goal in self.aims.goals.goals:
            if (
                goal.focus_area_name == self.phd_area_name
                and goal.state is not GoalState.DROPPED
            ):
                for work_name in goal.work_names:
                    yield work_name, BelongsToGoal(goal=goal)
        for extra in self.extra_work.works:
            if extra.focus_area_name == self.phd_area_name:
                yield (
                    WorkReferenceText().caseless_name_of(reference=extra.reference),
                    WrittenDownForPhd(extra=extra),
                )

    @cached_property
    def _names_waited_for(self) -> dict[str, tuple[str, ...]]:
        """
        What each piece of work cannot start before, by its name.
        """
        names: defaultdict[str, tuple[str, ...]] = defaultdict(tuple)
        for observed in self.aims.observations.works:
            for needed in observed.waits_for:
                names[observed.work_name] += (
                    WorkReferenceText().caseless_name_of(reference=needed),
                )
        for extra in self.extra_work.works:
            for waiting in extra.unblocks:
                names[WorkReferenceText().caseless_name_of(reference=waiting)] += (
                    WorkReferenceText().caseless_name_of(reference=extra.reference),
                )
        return dict(names)

    @cached_property
    def _closed_names(self) -> frozenset[str]:
        """
        The work that is over for certain, whose needs no longer matter.
        """
        return frozenset(
            chain(
                self.verdicts.by_work_name,
                (
                    observed.work_name
                    for observed in self.aims.observations.works
                    if self.aims.certain_end_of(work_name=observed.work_name)
                    is not None
                ),
                (
                    correction.work_name
                    for correction in self.corrections.corrections
                    if correction.set_aside is not None
                    and correction.set_aside.reason is not SetAsideReason.DEFERRED
                ),
            )
        )

    @cached_property
    def _title_by_name(self) -> dict[str, str]:
        """
        What each piece of work is, in the owner's plain words where they gave any.
        """
        return {
            **{
                observed.work_name: observed.title
                for observed in self.aims.observations.works
                if observed.title is not None
            },
            **{
                WorkReferenceText().caseless_name_of(
                    reference=extra.reference
                ): extra.title
                for extra in self.extra_work.works
            },
            **{
                correction.work_name: correction.plain_title
                for correction in self.corrections.corrections
                if correction.plain_title is not None
            },
        }
