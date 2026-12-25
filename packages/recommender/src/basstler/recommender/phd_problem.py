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

    reason: str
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

    reason: str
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
