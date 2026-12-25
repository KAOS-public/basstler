"""
How the owner brings single pieces of work to an end: with a result by a day, or with a
verdict that closes them.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from functools import cached_property
from typing import Annotated, Self

from pydantic import AfterValidator, AwareDatetime, ConfigDict

from basstler.recommender.goals import WorkResult
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.page_document import HasPageAnswer
from basstler.recommender.priority_policy import UNSET_LEFT_OUT, NamedPolicyEntry
from basstler.recommender.private_inputs import (
    CalendarDayText,
    HasWorkReference,
    PrivateInputs,
)

# %% a result by a day


class OwnerWord(NamedPolicyEntry, HasWorkReference, HasPageAnswer):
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

    @classmethod
    def last_words_among(cls, *, words: Iterable[Self]) -> tuple[Self, ...]:
        """
        :param words: What the owner settled, about a piece of work once or more.
        :return: The latest about each.
        """
        latest: dict[str, Self] = {}
        for word in words:
            earlier = latest.get(word.work_name)
            if earlier is None or earlier.given_at <= word.given_at:
                latest[word.work_name] = word
        return tuple(latest.values())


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

    def not_ended_by(self, *, verdicts: Verdicts) -> Commitments:
        """
        :param verdicts: Everything closed with a verdict.
        :return: Those that still hold, since their work was not stopped later.
        """
        verdict_by_name = verdicts.by_work_name
        return Commitments(
            works=tuple(
                commitment
                for commitment in self.works
                if (verdict := verdict_by_name.get(commitment.work_name)) is None
                or verdict.given_at < commitment.given_at
            )
        )


# %% a verdict


class Verdict(OwnerWord):
    """
    What the owner learned from work they stopped, which ends it as a result does.
    """

    text: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    What was learned and why it stops, in one sentence; ``None`` while the owner has not
    written it, which keeps the work stopped and brings nothing to an end yet.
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

    def not_reopened_by(self, *, commitments: Commitments) -> Verdicts:
        """
        :param commitments: Every result wanted.
        :return: Those that still hold, since nothing was wanted of their work later.
        """
        commitment_by_name = commitments.by_work_name
        return Verdicts(
            works=tuple(
                verdict
                for verdict in self.works
                if (commitment := commitment_by_name.get(verdict.work_name)) is None
                or commitment.given_at <= verdict.given_at
            )
        )
