"""
The problem the owner's PhD solves, and the work that serves it.
"""

from __future__ import annotations

from enum import StrEnum
from functools import cached_property
from typing import Annotated

from pydantic import AfterValidator, ConfigDict, Field

from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.priority_policy import NamedPolicyEntry
from basstler.recommender.private_inputs import (
    EvidenceBasis,
    HasWorkReference,
    PrivateInputs,
)
from basstler.recommender.text_to_owner import TextToOwner
from basstler.recommender.work_reference import (
    ExtraWorkReference,
    IssueReference,
    WorkReferenceText,
)

# %% the problem


class ProblemPart(NamedPolicyEntry):
    """
    One question the PhD answers.
    """

    identifier: Annotated[str, Field(alias="id")]
    """
    Its name in the file.
    """

    question: str
    """
    The question, in plain words.
    """

    shown_by: str
    """
    What would show that it is answered.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.identifier


class PhdProblem(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.PHD_PROBLEM.name)
):
    """
    The problem as the owner states it, or as it was proposed to them.
    """

    statement: str = ""
    """
    The problem, empty while nobody wrote it down.
    """

    hypothesis: str = ""
    """
    What the PhD claims solves it.
    """

    parts: Annotated[
        tuple[ProblemPart, ...], AfterValidator(NamedPolicyEntry.refuse_repeated_names)
    ] = ()
    """
    The questions it consists of.
    """

    confirmed: bool = False
    """
    Whether the owner agreed to it.
    """

    @cached_property
    def part_by_identifier(self) -> dict[str, ProblemPart]:
        """
        Each of :attr:`parts` by its name.
        """
        return {part.identifier: part for part in self.parts}


# %% what serves it


class ServingWay(StrEnum):
    """
    What work does for a part of the problem.
    """

    SOLVE = "solve"
    RESEARCH = "research"
    WRITE = "write"
    READ = "read"
    EXPERIMENT = "experiment"


class ServedPart(HasWorkReference):
    """
    One piece of work with the part of the problem it serves.
    """

    part: str
    """
    The part's name.
    """

    how: ServingWay
    """
    What the work does for it.
    """

    reason: TextToOwner
    """
    Why the part needs it, in one sentence.
    """

    basis: EvidenceBasis
    """
    What the reason rests on.
    """


class PhdDuty(HasWorkReference):
    """
    Work the PhD needs whatever its problem is, such as the outline of the thesis.
    """

    reason: TextToOwner
    """
    Why it is needed, in one sentence.
    """


class ServedParts(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.SERVED_PARTS.name)
):
    """
    All work that serves the problem, nothing known while there is none.
    """

    works: tuple[ServedPart, ...] = ()
    """
    Each piece of work once for every part it serves.
    """

    duties: tuple[PhdDuty, ...] = ()
    """
    The work needed whatever the problem is.
    """

    @property
    def names_any_work(self) -> bool:
        """
        Whether somebody said which work the PhD takes.
        """
        return bool(self.works or self.duties)


# %% what finished work did for it


class FinishedService(StrEnum):
    """
    Whether a finished piece of work counts for the PhD.
    """

    SERVES = "serves"
    NEEDED_FIRST = "needed first"
    NOTHING = "no"


class JudgedFinish(HasWorkReference, config=ConfigDict(extra="ignore")):
    """
    What a reader said a finished piece of work did for the problem.
    """

    counts: FinishedService
    """
    Whether it counts.
    """

    title: str
    """
    What the work was.
    """

    unsure: bool = False
    """
    Whether a fair second reader could decide the other way.
    """

    pull_request_number: Annotated[int | None, Field(alias="pull_request")] = None
    """
    The number of its pull request, ``None`` when nothing says.
    """

    @property
    def is_for_phd(self) -> bool:
        """
        Whether it counts for certain.
        """
        return self.counts is not FinishedService.NOTHING and not self.unsure

    @property
    def pull_request_name(self) -> str | None:
        """
        Its pull request as
        :class:`~basstler.recommender.work_reference.WorkReferenceText` writes one,
        ``None`` when nothing says which.
        """
        if self.pull_request_number is None or isinstance(
            self.work, ExtraWorkReference
        ):
            return None
        return WorkReferenceText().caseless_name_of(
            reference=IssueReference(
                repository=(
                    self.work.repository
                    if isinstance(self.work, IssueReference)
                    else self.work.notes_repository
                ),
                number=self.pull_request_number,
            )
        )


class FinishedParts(
    PrivateInputs,
    config=ConfigDict(title=PrivateInputFile.FINISHED_PARTS.name, extra="ignore"),
):
    """
    What finished work did for the problem, nothing known while nobody read it.
    """

    works: tuple[JudgedFinish, ...] = ()
    """
    Each piece of finished work that was read.
    """

    @cached_property
    def _judgement_by_name(self) -> dict[str, JudgedFinish]:
        """
        Each of :attr:`works` by its name, and by the number of its pull request.
        """
        return {
            **{
                judged.pull_request_name: judged
                for judged in self.works
                if judged.pull_request_name is not None
            },
            **{judged.work_name: judged for judged in self.works},
        }

    def judgement_of(
        self, *, work_name: str, pull_request_name: str | None
    ) -> JudgedFinish | None:
        """
        :param work_name: A piece of finished work, its name in lower case.
        :param pull_request_name: Its pull request, ``None`` without one.
        :return: What was said of it, ``None`` when nobody read it.
        """
        return self._judgement_by_name.get(work_name) or self._judgement_by_name.get(
            pull_request_name
        )
