"""
What a session judged of new work nobody had judged, and which work it gave no answer
about.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import replace
from datetime import date
from enum import StrEnum
from functools import cached_property
from typing import Annotated, Self

from pydantic import AfterValidator, ConfigDict, Field

from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.priority_policy import (
    UNSET_LEFT_OUT,
    NamedPolicyEntry,
    PolicySection,
)
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitJudgement,
    BenefitSize,
    CalendarDayText,
    EvidenceBasis,
    HasWorkOrPlanReference,
    PrivateInputs,
)
from basstler.recommender.text_to_owner import TextToOwner

# %% an opinion about work


class SizeForBeneficiary(NamedPolicyEntry):
    """
    How much work helps one beneficiary.
    """

    beneficiary: Beneficiary
    """
    Whom it helps.
    """

    size: BenefitSize
    """
    How much it helps.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.beneficiary


class WorkOpinion(PolicySection):
    """
    Whom work helps, and why it may not.
    """

    sizes: Annotated[
        tuple[SizeForBeneficiary, ...],
        AfterValidator(NamedPolicyEntry.refuse_repeated_names),
    ]
    """
    How much it helps each beneficiary that was judged.
    """

    reason: TextToOwner
    """
    What would be better for the owner with it.
    """

    counter_argument: TextToOwner
    """
    The best reason it may not be worth doing.
    """

    focus_area_name: str | None = None
    """
    The area it is for, ``None`` when nothing says.
    """


class CompleteWorkOpinion(WorkOpinion):
    """
    An opinion that leaves no beneficiary out.
    """

    sizes: Annotated[
        tuple[SizeForBeneficiary, ...],
        Field(min_length=len(Beneficiary)),
        AfterValidator(NamedPolicyEntry.refuse_repeated_names),
    ]
    """
    How much it helps each beneficiary.
    """


class SessionJudgement(CompleteWorkOpinion, NamedPolicyEntry, HasWorkOrPlanReference):
    """
    What a session judged of one piece of work or one whole plan.
    """

    judged_on: Annotated[date, CalendarDayText()] = Field(kw_only=True)
    """
    The day of the judgement.
    """

    judged_text: str = Field(kw_only=True)
    """
    The title and notes it was made from.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.work_name

    @property
    def benefits(self) -> tuple[BenefitJudgement, ...]:
        """
        The judgement for each beneficiary, which rests on an opinion.
        """
        return tuple(
            BenefitJudgement(
                work=self.work,
                beneficiary=judged.beneficiary,
                size=judged.size,
                basis=EvidenceBasis.OPINION,
                reason=self.reason,
                counter_argument=self.counter_argument,
            )
            for judged in self.sizes
        )


# %% no opinion


class NoAnswerReason(StrEnum):
    """
    Why a session gave no answer that counts.
    """

    NO_PROGRAM = "no_program"
    """
    There is no ``claude`` to ask, so nothing was asked.
    """

    TOO_SLOW = "too_slow"
    REFUSED = "refused"
    """
    The program ended with an error.
    """

    UNREADABLE = "unreadable"
    """
    The answer breaks a rule or leaves the work out.
    """


class NoAnswer(PolicySection):
    """
    That a session gave no answer, and why.
    """

    reason: NoAnswerReason
    """
    Why.
    """

    said: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    What the program said instead, ``None`` when it said nothing.
    """


class WorkNotJudged(NamedPolicyEntry, HasWorkOrPlanReference):
    """
    Work a session gave no answer about.
    """

    day: Annotated[date, CalendarDayText()]
    """
    The day it was to be judged on.
    """

    cause: NoAnswer
    """
    What went wrong.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.work_name


# %% the file


class SessionJudgements(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.SESSION_JUDGEMENTS.name)
):
    """
    Everything a session judged, which counts only where nobody else judged.
    """

    judgements: Annotated[
        tuple[SessionJudgement, ...],
        AfterValidator(NamedPolicyEntry.refuse_repeated_names),
    ] = ()
    """
    At most one judgement of a piece of work or a whole plan.
    """

    not_judged: Annotated[
        tuple[WorkNotJudged, ...],
        AfterValidator(NamedPolicyEntry.refuse_repeated_names),
    ] = ()
    """
    The work no answer came about on the last day any was looked for.
    """

    @cached_property
    def by_work_name(self) -> dict[str, SessionJudgement]:
        """
        Each judgement by its :attr:`~HasWorkOrPlanReference.work_name`.
        """
        return {judgement.work_name: judgement for judgement in self.judgements}

    def area_of(self, *, work_name: str) -> str | None:
        """
        :param work_name: A piece of work or a whole plan, its name in lower case.
        :return: The area the session gave it, ``None`` when it gave none.
        """
        judgement = self.by_work_name.get(work_name)
        return None if judgement is None else judgement.focus_area_name

    def still_true_of(
        self, *, text_by_work_name: Mapping[str, str], area_names: Collection[str]
    ) -> Self:
        """
        :param text_by_work_name: What some of the work says today, by its name.
        :param area_names: The focus areas there are today.
        :return: Without each judgement of a text that changed since, and without an
            area that is gone.
        """
        return replace(
            self,
            judgements=tuple(
                judgement
                if judgement.focus_area_name in (None, *area_names)
                else replace(judgement, focus_area_name=None)
                for judgement in self.judgements
                if text_by_work_name.get(judgement.work_name, judgement.judged_text)
                == judgement.judged_text
            ),
        )

    def causes_on(self, *, day: date) -> dict[str, NoAnswer]:
        """
        :param day: A day.
        :return: Why no answer came then, by the name of each piece of work.
        """
        return {
            entry.work_name: entry.cause
            for entry in self.not_judged
            if entry.day == day
        }
