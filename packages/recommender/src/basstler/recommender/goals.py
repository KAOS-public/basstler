"""
What the owner wants done by a day, and the work it takes.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Annotated

import pydantic
from pydantic import AfterValidator, ConfigDict, Field

from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.priority_policy import UNSET_LEFT_OUT, NamedPolicyEntry
from basstler.recommender.private_inputs import CalendarDayText, PrivateInputs
from basstler.recommender.work_reference import WorkNamedInFile, WorkReferenceText

# %% one goal


class GoalFit(StrEnum):
    """
    Whether a goal's open work fits before its deadline.
    """

    YES = "yes"
    TIGHT = "tight"
    NO = "no"


class WorkResult(StrEnum):
    """
    What work brought to an end leaves behind.
    """

    PAPER = "paper"
    THESIS = "thesis"
    DEMO = "demo"
    EXPERIMENT = "experiment"
    BENCHMARK = "benchmark"
    INSIGHT = "insight"
    VERDICT = "verdict"
    TOOL = "tool"


class GoalState(StrEnum):
    """
    Whether the owner goes after a goal.
    """

    ACTIVE = "active"
    """
    Its work is aimed at it.
    """

    UNDECIDED = "undecided"
    """
    Its work is held until they decide.
    """

    DROPPED = "dropped"
    """
    Its work is held for good.
    """


class Goal(NamedPolicyEntry):
    """
    One thing the owner wants done by a day.
    """

    identifier: Annotated[str, Field(alias="id")]
    """
    Its short name, which no other goal has.
    """

    title: str
    """
    What it is, in plain words.
    """

    focus_area_name: Annotated[str, Field(alias="area")]
    """
    The area it is for.
    """

    deadline: Annotated[date, CalendarDayText()]
    """
    Its last day.
    """

    works: tuple[WorkNamedInFile, ...] = ()
    """
    All the work it takes, none while nothing is planned for it.
    """

    reserve_days: pydantic.NonNegativeInt = 0
    """
    The working days before :attr:`deadline` kept free for what goes wrong.
    """

    state: GoalState = GoalState.ACTIVE
    """
    Whether the owner goes after it.
    """

    result: Annotated[WorkResult | None, UNSET_LEFT_OUT] = None
    """
    What it leaves behind, ``None`` while nobody said.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.identifier

    @property
    def work_names(self) -> tuple[str, ...]:
        """
        The name of each of :attr:`works`, the same in whichever letter case.
        """
        return tuple(
            dict.fromkeys(
                WorkReferenceText().caseless_name_of(reference=work)
                for work in self.works
            )
        )


# %% the file


class Goals(PrivateInputs, config=ConfigDict(title=PrivateInputFile.GOALS.name)):
    """
    Every goal, decided or not.
    """

    goals: Annotated[
        tuple[Goal, ...], AfterValidator(NamedPolicyEntry.refuse_repeated_names)
    ] = ()
    """
    Each of them.
    """
