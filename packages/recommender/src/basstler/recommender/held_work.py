"""
The work that waits for an answer the owner is asked for on another page.
"""

from __future__ import annotations

from typing import Annotated, Self

import pydantic
from pydantic import ConfigDict, Field

from basstler.recommender.exceptions import HoldsNothing
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.priority_policy import UNSET_LEFT_OUT, PolicySection
from basstler.recommender.private_inputs import PrivateInputs
from basstler.recommender.work_reference import WorkNamedInFile, WorkReferenceText

# %% one answer owed


class HeldWork(PolicySection):
    """
    The work one answer decides about.
    """

    until: str
    """
    What the owner does first, completing "held until".
    """

    asked_at: str
    """
    The page that asks them.
    """

    goal_identifier: Annotated[str | None, Field(alias="goal"), UNSET_LEFT_OUT] = None
    """
    The goal whose every work is held but for what another active goal takes too,
    ``None`` when the answer is about single pieces.
    """

    works: tuple[WorkNamedInFile, ...] = ()
    """
    The single pieces held.
    """

    @pydantic.model_validator(mode="after")
    def refuse_holding_nothing(self) -> Self:
        """
        :raises HoldsNothing: If the entry names no goal and no work.
        :return: The entry.
        """
        if self.works or self.goal_identifier is not None:
            return self
        raise HoldsNothing(until=self.until)

    @property
    def work_names(self) -> tuple[str, ...]:
        """
        The name of each of :attr:`works`, the same in whichever letter case.
        """
        return tuple(
            WorkReferenceText().caseless_name_of(reference=work) for work in self.works
        )


# %% the file


class HeldWorks(PrivateInputs, config=ConfigDict(title=PrivateInputFile.HELD.name)):
    """
    Everything that waits for such an answer.
    """

    held: tuple[HeldWork, ...] = ()
    """
    Each answer owed.
    """

    @property
    def goal_identifiers(self) -> frozenset[str]:
        """
        Every goal held.
        """
        return frozenset(
            held.goal_identifier
            for held in self.held
            if held.goal_identifier is not None
        )

    def entry_about(
        self, *, work_name: str, goal_identifiers: frozenset[str]
    ) -> HeldWork | None:
        """
        :param work_name: A piece of work, its name in lower case.
        :param goal_identifiers: The goals it belongs to.
        :return: The answer that decides about it, one that names it leading; ``None``
            when none does.
        """
        naming = [held for held in self.held if work_name in held.work_names]
        by_goal = [
            held for held in self.held if held.goal_identifier in goal_identifiers
        ]
        return next(iter((*naming, *by_goal)), None)
