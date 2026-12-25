"""
How the owner brings single pieces of work to an end: with a result by a day, or with a
verdict that closes them.
"""

from __future__ import annotations

from datetime import date
from functools import cached_property
from typing import Annotated

from pydantic import AfterValidator, AwareDatetime, ConfigDict

from basstler.recommender.goals import WorkResult
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.priority_policy import UNSET_LEFT_OUT, NamedPolicyEntry
from basstler.recommender.private_inputs import (
    CalendarDayText,
    HasWorkReference,
    PrivateInputs,
)

# %% a result by a day


class OwnerWord(NamedPolicyEntry, HasWorkReference):
    """
    What the owner settled about one piece of work, the last word on it alone.
    """

    given_at: AwareDatetime
    """
    When they settled it.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.work_name


class Commitment(OwnerWord):
    """
    A result the owner wants from a piece of work.
    """

    result: WorkResult
    """
    What it leaves behind.
    """

    result_text: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    The result in the owner's words, ``None`` without any.
    """

    day: Annotated[date | None, CalendarDayText(), UNSET_LEFT_OUT] = None
    """
    The last day for it, ``None`` while they gave none, which aims at nothing yet.
    """


class Commitments(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.COMMITMENTS.name)
):
    """
    Every result wanted.
    """

    works: Annotated[
        tuple[Commitment, ...], AfterValidator(NamedPolicyEntry.refuse_repeated_names)
    ] = ()
    """
    Each of them, one for a piece of work.
    """

    @cached_property
    def by_work_name(self) -> dict[str, Commitment]:
        """
        Each by its :attr:`~HasWorkReference.work_name`.
        """
        return {commitment.work_name: commitment for commitment in self.works}


# %% a verdict


class Verdict(OwnerWord):
    """
    What the owner learned from work they stopped, which ends it as a result does.
    """

    text: str
    """
    What was learned and why it stops, in one sentence.
    """


class Verdicts(PrivateInputs, config=ConfigDict(title=PrivateInputFile.VERDICTS.name)):
    """
    Everything closed with a verdict.
    """

    works: Annotated[
        tuple[Verdict, ...], AfterValidator(NamedPolicyEntry.refuse_repeated_names)
    ] = ()
    """
    Each of them, one for a piece of work.
    """

    @cached_property
    def by_work_name(self) -> dict[str, Verdict]:
        """
        Each by its :attr:`~HasWorkReference.work_name`.
        """
        return {verdict.work_name: verdict for verdict in self.works}
