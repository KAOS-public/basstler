"""
The work the owner put off, which stays off the list until a day of their choice.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from enum import StrEnum
from functools import cached_property
from typing import Annotated

from pydantic import AwareDatetime, ConfigDict

from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.page_document import (
    HasPageAnswer,
    PageDocumentPath,
    PageDocumentPathText,
)
from basstler.recommender.priority_policy import UNSET_LEFT_OUT, PolicySection
from basstler.recommender.private_inputs import (
    CalendarDayText,
    HasWorkReference,
    PrivateInputs,
)
from basstler.recommender.work_reference import WorkNamedInFile

# %% what brings it back


class ReturnEvent(StrEnum):
    """
    What has to happen before work put off comes back.
    """

    MERGED = "merged"
    """
    The pull request of other work is merged.
    """

    DONE = "done"
    """
    Other work is finished.
    """

    ASKED = "asked"
    """
    The owner says that it is time; nothing that is read can tell.
    """


class ReturnCondition(PolicySection):
    """
    The other work whose end brings work back that was put off.
    """

    event: ReturnEvent
    """
    What has to happen.
    """

    work: Annotated[WorkNamedInFile | None, UNSET_LEFT_OUT] = None
    """
    The other work, ``None`` when only the owner can tell.
    """

    pull_request_number: Annotated[int | None, UNSET_LEFT_OUT] = None
    """
    The number of its pull request, ``None`` without one.
    """

    @property
    def is_told_by_owner(self) -> bool:
        """
        Whether only the owner's word fulfils it, also where it names other work, which
        then waits for the work put off itself.
        """
        return self.event is ReturnEvent.ASKED


# %% one piece of work


class SnoozedWork(HasWorkReference, HasPageAnswer):
    """
    One time a piece of work was put off.
    """

    until: Annotated[date | None, CalendarDayText()]
    """
    The first day it may be listed again, ``None`` when no day brings it back.
    """

    reason: str
    """
    Why it was put off, in the owner's words where they gave any.
    """

    put_off_on: Annotated[date | None, CalendarDayText(), UNSET_LEFT_OUT] = None
    """
    The day of the list it was put off from, ``None`` when nothing says.
    """

    put_off_at: Annotated[AwareDatetime | None, UNSET_LEFT_OUT] = None
    """
    The moment it was put off, ``None`` when nothing says.
    """

    waits_for: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    What has to happen before it comes back, in the owner's words, ``None`` when they
    named nothing.
    """

    returns_after: Annotated[ReturnCondition | None, UNSET_LEFT_OUT] = None
    """
    The same as the owner confirmed it, ``None`` while they did not.
    """

    @property
    def is_waiting(self) -> bool:
        """
        Whether something else has to happen before it comes back.
        """
        return self.waits_for is not None or self.returns_after is not None

    @property
    def lacks_condition(self) -> bool:
        """
        Whether the owner still has to say which work they mean.
        """
        return self.waits_for is not None and self.returns_after is None

    def holds_on(self, *, day: date) -> bool:
        """
        :param day: A day.
        :return: Whether no day has brought the work back by then.
        """
        return self.until is None or day < self.until


# %% what a sentence means


class WaitReading(PolicySection):
    """
    What one sentence of the owner on what put off work waits for means, read by hand.
    """

    page_answer: Annotated[PageDocumentPath, PageDocumentPathText()]
    """
    The answer the sentence stands in.
    """

    sentence: str
    """
    The sentence that was read; the reading holds only while the answer says the same.
    """

    returns_after: Annotated[ReturnCondition | None, UNSET_LEFT_OUT] = None
    """
    The work it means, ``None`` when it describes a rule of the list, which then decides
    when the work comes back.
    """

    def applied_to(self, *, put_off: SnoozedWork) -> SnoozedWork:
        """
        :param put_off: Work put off by the answer.
        :return: It with what the sentence means.
        """
        if put_off.waits_for != self.sentence.strip():
            return put_off
        if self.returns_after is None:
            return replace(put_off, until=put_off.put_off_on)
        return replace(put_off, returns_after=self.returns_after)


class WaitReadings(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.WAIT_READINGS.name)
):
    """
    Each sentence that was read.
    """

    readings: tuple[WaitReading, ...] = ()
    """
    The readings, one an answer.
    """

    @cached_property
    def reading_by_answer(self) -> dict[PageDocumentPath, WaitReading]:
        """
        Each reading by the answer it is of.
        """
        return {reading.page_answer: reading for reading in self.readings}


# %% the file


class SnoozedWorks(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.SNOOZED.name)
):
    """
    Every time work was put off, past ones included.
    """

    works: tuple[SnoozedWork, ...] = ()
    """
    Each of them, a piece of work as often as it was put off.
    """

    def understood_by(self, *, readings: WaitReadings) -> SnoozedWorks:
        """
        :param readings: What the owner's sentences mean.
        :return: The work put off, with the work each sentence read means.
        """
        reading_by_answer = readings.reading_by_answer
        return SnoozedWorks(
            works=tuple(
                put_off
                if (reading := reading_by_answer.get(put_off.page_answer)) is None
                else reading.applied_to(put_off=put_off)
                for put_off in self.works
            )
        )

    def last_about(self, *, work_name: str) -> SnoozedWork | None:
        """
        :param work_name: The :attr:`~HasWorkReference.work_name` of a piece of work.
        :return: The last time it was put off, ``None`` when it never was; one of an
            unknown moment comes before every other, and later in the file is later.
        """
        put_off = [
            snoozed
            for snoozed in reversed(self.works)
            if snoozed.work_name == work_name
        ]
        return max(
            put_off,
            key=lambda snoozed: snoozed.put_off_at or datetime.min.replace(tzinfo=UTC),
            default=None,
        )

    def count_days_put_off(self, *, work_name: str, after: date | None) -> int:
        """
        :param work_name: The :attr:`~HasWorkReference.work_name` of a piece of work.
        :param after: The day the owner last said they want it, ``None`` when they never
            did.
        :return: On how many days since then they put it off.
        """
        return len(
            {
                snoozed.put_off_on
                for snoozed in self.works
                if snoozed.work_name == work_name
                and snoozed.put_off_on is not None
                and (after is None or snoozed.put_off_on > after)
            }
        )
